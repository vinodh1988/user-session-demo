"""Measure a local workshop request and report it through the browser incident API."""
import argparse
import json
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from uuid import uuid4

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--base", default="http://127.0.0.1:8090")
args = parser.parse_args()
base = args.base.rstrip("/")
with urlopen(base + "/api/workshops", timeout=10) as response:
    workshop = json.load(response)[0]["id"]

def availability(scenario):
    query = urlencode({"workshop": workshop, "scenario": scenario})
    started = time.monotonic()
    with urlopen(base + "/api/availability?" + query, timeout=10) as response:
        json.load(response)
        code = response.status
    elapsed = round((time.monotonic() - started) * 1000, 2)
    print(f"{scenario}: HTTP {code}, {elapsed:.0f} ms", flush=True)
    return code, elapsed

availability("baseline")
code, duration = availability("slow")
request_id = str(uuid4())
payload = {
    "event_id": request_id, "request_id": request_id, "session_id": str(uuid4()),
    "scenario": "slow", "observed_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    "duration_ms": duration, "http_status": code,
}
request = Request(base + "/api/incidents", data=json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json"}, method="POST")
with urlopen(request, timeout=10) as response:
    response.read()
    print(f"Incident HTTP {response.status}, request {request_id}", flush=True)
availability("recovery")
