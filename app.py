"""Workshop registration demo with a controlled availability delay."""
from http import HTTPStatus
import os
from pathlib import Path
from time import sleep
from uuid import uuid4

from flask import Flask, Response, jsonify, request, send_from_directory

from incidents import incidents, initialize, threshold_ms

WEB = Path(__file__).resolve().parent / "web"
WORKSHOPS = {
    "observability": {
        "title": "Observability fundamentals", "track": "Operations", "duration": "60 min",
        "description": "Follow a request from the browser to the backend.",
        "slots": ["10:00", "14:00", "16:30"],
    },
    "incident-response": {
        "title": "Incident response lab", "track": "Reliability", "duration": "75 min",
        "description": "Practice triage and build a clear incident timeline.",
        "slots": ["09:30", "13:00", "15:30"],
    },
    "performance": {
        "title": "Web performance clinic", "track": "Frontend", "duration": "45 min",
        "description": "Turn a slow interaction into a measurable improvement.",
        "slots": ["11:00", "14:30", "17:00"],
    },
}
DELAYS = {"baseline": 0.2, "slow": 3.0, "recovery": 0.2}
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 4096
app.register_blueprint(incidents)
initialize()


def load_index():
    snippet_file = Path(os.getenv("RUM_SNIPPET_FILE", "/run/rum/rum-snippet.html"))
    snippet = snippet_file.read_text(encoding="utf-8-sig") if snippet_file.is_file() else ""
    return (WEB / "index.html").read_text(encoding="utf-8").replace("<!-- RUM_SNIPPET -->", snippet)


@app.after_request
def configure_response(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/")
def index():
    return Response(load_index().replace("{{INCIDENT_THRESHOLD_MS}}", str(threshold_ms())), mimetype="text/html")


@app.get("/incidents")
def incident_inbox():
    return send_from_directory(WEB, "incidents.html")


@app.get("/incidents.js")
@app.get("/app.js")
@app.get("/style.css")
def browser_asset():
    return send_from_directory(WEB, request.path.removeprefix("/"))


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/api/workshops")
def workshops():
    return jsonify([
        {"id": key, **{k: v for k, v in workshop.items() if k != "slots"}}
        for key, workshop in WORKSHOPS.items()
    ])


@app.get("/api/availability")
def availability():
    workshop = WORKSHOPS.get(request.args.get("workshop", ""))
    delay = DELAYS.get(request.args.get("scenario", "baseline"))
    if workshop is None or delay is None:
        return jsonify(error="Select a valid workshop and scenario."), HTTPStatus.BAD_REQUEST
    sleep(delay)
    return jsonify(slots=workshop["slots"])


@app.post("/api/registrations")
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Select a valid workshop and slot."), HTTPStatus.BAD_REQUEST
    workshop_id = data.get("workshop")
    slot = data.get("slot")
    workshop = WORKSHOPS.get(workshop_id) if isinstance(workshop_id, str) else None
    if workshop is None or slot not in workshop["slots"]:
        return jsonify(error="Select a valid workshop and slot."), HTTPStatus.BAD_REQUEST
    return jsonify(
        reference=uuid4().hex[:8].upper(), workshop=workshop["title"], slot=slot
    ), HTTPStatus.CREATED


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "8080")), threaded=True)
