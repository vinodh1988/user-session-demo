"""SQLite-backed intake for individual slow requests and Dynatrace problems."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hmac
import json
import math
import os
from pathlib import Path
import re
import sqlite3

from flask import Blueprint, jsonify, request

incidents = Blueprint("incidents", __name__)
SOURCES = ("browser", "dynatrace")
SCENARIOS = ("baseline", "slow", "recovery")
IDENTIFIER = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
UTC = timezone.utc


def threshold_ms():
    value = int(os.getenv("INCIDENT_THRESHOLD_MS", "1000"))
    if not 1 <= value <= 300000:
        raise ValueError("INCIDENT_THRESHOLD_MS must be between 1 and 300000")
    return value


def now_utc():
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def connect():
    target = Path(os.getenv("INCIDENT_DB_PATH", "data/incidents.sqlite3"))
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(target, timeout=5)
    connection.row_factory = sqlite3.Row
    return connection


def initialize():
    with closing(connect()) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                source TEXT NOT NULL,
                event_id TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                received_at TEXT NOT NULL,
                action TEXT NOT NULL,
                scenario TEXT NOT NULL,
                duration_ms REAL NOT NULL,
                threshold_ms INTEGER NOT NULL,
                http_status INTEGER NOT NULL,
                session_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                problem_id TEXT,
                trace_id TEXT,
                dynatrace_session_id TEXT,
                PRIMARY KEY (source, event_id)
            )
        """)


def identifier(value, field, optional=False):
    if optional and value in (None, ""):
        return None
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f"Invalid {field}.")
    return value


def parse_event(payload, source):
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object.")
    duration = payload.get("duration_ms")
    if (isinstance(duration, bool) or not isinstance(duration, (float, int))
            or not math.isfinite(duration) or not 0 <= duration <= 300000):
        raise ValueError("Invalid duration_ms.")
    threshold = threshold_ms()
    if duration <= threshold:
        raise ValueError("Duration did not exceed the threshold.")
    status = payload.get("http_status")
    if type(status) is not int or not 100 <= status <= 599:
        raise ValueError("Invalid http_status.")
    if payload.get("scenario") not in SCENARIOS:
        raise ValueError("Invalid scenario.")
    event_id = identifier(payload.get("event_id"), "event_id")
    if source == "browser" and payload.get("request_id") != event_id:
        raise ValueError("Browser event_id and request_id must match.")
    problem_id = identifier(payload.get("problem_id"), "problem_id", optional=source == "browser")
    observed = payload.get("observed_at")
    if observed:
        if not isinstance(observed, str) or not 1 <= len(observed) <= 40:
            raise ValueError("Invalid observed_at.")
        timestamp = datetime.fromisoformat(observed.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("observed_at needs a time zone.")
        observed = timestamp.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return {
        "source": source,
        "event_id": event_id,
        "observed_at": observed or now_utc(),
        "received_at": now_utc(),
        "action": "Find available slots",
        "scenario": payload["scenario"],
        "duration_ms": round(duration, 2),
        "threshold_ms": threshold,
        "http_status": status,
        "session_id": identifier(payload.get("session_id"), "session_id"),
        "request_id": identifier(payload.get("request_id"), "request_id"),
        "problem_id": problem_id if source == "dynatrace" else None,
        "trace_id": identifier(payload.get("trace_id"), "trace_id", optional=True),
        "dynatrace_session_id": identifier(payload.get("dynatrace_session_id"), "dynatrace_session_id", optional=True),
    }


def webhook_secret():
    path = Path(os.getenv("INCIDENT_TOKEN_FILE", "/run/incident/webhook-token"))
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def receipt(secret, request_id):
    return hmac.digest(secret.encode(), ("workshop-incident:" + request_id).encode(), "sha256").hex()


def intake(source):
    try:
        event = parse_event(request.get_json(silent=True), source)
    except (ValueError, OverflowError) as error:
        return jsonify(error=str(error)), 422

    return store_event(event)


def store_event(event):
    with closing(connect()) as db, db:
        inserted = db.execute("""
            INSERT INTO incidents VALUES (
                :source,:event_id,:observed_at,:received_at,:action,:scenario,:duration_ms,
                :threshold_ms,:http_status,:session_id,:request_id,:problem_id,:trace_id,
                :dynatrace_session_id
            ) ON CONFLICT (source,event_id) DO NOTHING
        """, event).rowcount == 1

    if inserted and event["source"] == "browser":
        data = {"event": "workshop_slow_request", **event}
        secret = webhook_secret()
        if secret:
            data["workflow_receipt"] = receipt(secret, event["request_id"])
        print(json.dumps(data, separators=(",", ":")), flush=True)
    return jsonify(event_id=event["event_id"], stored=inserted), 201 if inserted else 200


@incidents.post("/api/incidents")
def browser_incident():
    return intake("browser")


@incidents.post("/webhooks/dynatrace")
def dynatrace_incident():
    secret = webhook_secret()
    if not secret:
        return jsonify(error="Webhook authentication is not configured."), 503
    auth = request.headers.get("Authorization", "")
    if hmac.compare_digest(auth.encode(), ("Bearer " + secret).encode()):
        return intake("dynatrace")

    payload = request.get_json(silent=True)
    try:
        if not isinstance(payload, dict):
            raise ValueError
        request_id = identifier(payload.get("request_id"), "request_id")
        problem_id = identifier(payload.get("problem_id"), "problem_id")
        proof = payload.get("receipt")
        if not isinstance(proof, str) or not re.fullmatch(r"[a-f0-9]{64}", proof):
            raise ValueError
        if not hmac.compare_digest(proof, receipt(secret, request_id)):
            raise ValueError
    except ValueError:
        return jsonify(error="Unauthorized."), 401

    since = (datetime.now(UTC) - timedelta(minutes=30)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    with closing(connect()) as db:
        original = db.execute(
            "SELECT * FROM incidents WHERE source = 'browser' AND event_id = ? AND request_id = ? AND received_at >= ?",
            (request_id, request_id, since),
        ).fetchone()
    if original is None:
        return jsonify(error="No recent browser request matches this receipt."), 404
    event = dict(original, source="dynatrace", event_id=request_id, problem_id=problem_id, received_at=now_utc())
    return store_event(event)


@incidents.get("/api/incidents")
def list_incidents():
    source = request.args.get("source")
    if source and source not in SOURCES:
        return jsonify(error="Unknown source."), 400
    with closing(connect()) as db:
        rows = db.execute(
            "SELECT * FROM incidents WHERE (? IS NULL OR source = ?) "
            "ORDER BY received_at DESC, rowid DESC LIMIT 100",
            (source or None, source or None),
        ).fetchall()
    return jsonify([dict(row) for row in rows])
