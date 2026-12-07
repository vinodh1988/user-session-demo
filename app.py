"""Workshop registration demo with a controlled availability delay."""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from time import sleep
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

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
MAX_BODY = 4096


def load_index():
    snippet_file = Path(os.getenv("RUM_SNIPPET_FILE", "/run/rum/rum-snippet.html"))
    snippet = snippet_file.read_text(encoding="utf-8-sig") if snippet_file.is_file() else ""
    return (WEB / "index.html").read_text(encoding="utf-8").replace("<!-- RUM_SNIPPET -->", snippet)


class Handler(BaseHTTPRequestHandler):
    def respond(self, code, body, content_type):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, body, code=HTTPStatus.OK):
        self.respond(code, json.dumps(body).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            return self.respond(HTTPStatus.OK, load_index().encode(), "text/html; charset=utf-8")
        if url.path in ("/app.js", "/style.css"):
            asset = WEB / url.path.removeprefix("/")
            mime = "text/javascript" if asset.suffix == ".js" else "text/css"
            return self.respond(HTTPStatus.OK, asset.read_bytes(), mime + "; charset=utf-8")
        if url.path == "/health":
            return self.send_json({"status": "ok"})
        if url.path == "/api/workshops":
            return self.send_json([
                {"id": key, **{k: v for k, v in workshop.items() if k != "slots"}}
                for key, workshop in WORKSHOPS.items()
            ])
        if url.path == "/api/availability":
            query = parse_qs(url.query)
            workshop = WORKSHOPS.get(query.get("workshop", [""])[0])
            delay = DELAYS.get(query.get("scenario", ["baseline"])[0])
            if workshop is None or delay is None:
                return self.send_json({"error": "Select a valid workshop and scenario."}, HTTPStatus.BAD_REQUEST)
            sleep(delay)
            return self.send_json({"slots": workshop["slots"]})
        return self.send_json({"error": "Not found."}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if self.path != "/api/registrations":
            return self.send_json({"error": "Not found."}, HTTPStatus.NOT_FOUND)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
            workshop_id = data.get("workshop")
            slot = data.get("slot")
            if not isinstance(workshop_id, str) or not isinstance(slot, str):
                raise ValueError
            workshop = WORKSHOPS.get(workshop_id)
            if not workshop or slot not in workshop["slots"]:
                raise ValueError
        except (ValueError, UnicodeError):
            return self.send_json({"error": "Select a valid workshop and slot."}, HTTPStatus.BAD_REQUEST)
        return self.send_json(
            {"reference": uuid4().hex[:8].upper(), "workshop": workshop["title"], "slot": slot},
            HTTPStatus.CREATED,
        )


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler).serve_forever()
