"""Build a private workflow that sends a workshop latency problem to Issue Tracking."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--endpoint", required=True)
parser.add_argument("--vault-entry", required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
url = urlsplit(args.endpoint)
if (url.scheme != "https" or not url.hostname or url.username or url.password
        or url.path != "/webhooks/dynatrace" or url.query or url.fragment):
    parser.error("Expected an HTTPS URL ending in /webhooks/dynatrace")

script = Path(__file__).with_name("deliver-issue-board.mjs").read_text(encoding="utf-8")
script = script.replace("__ENDPOINT__", json.dumps(args.endpoint)).replace(
    "__VAULT_ENTRY__", json.dumps(args.vault_entry)
)
definition = {
    "title": "Workshop Latency to Issue Board",
    "description": "Send the public-safe workshop alert and stable problem ID to Issue Tracking.",
    "isPrivate": True,
    "schemaVersion": 3,
    "tasks": {"deliver_issue": {
        "name": "deliver_issue",
        "action": "dynatrace.automations:run-javascript",
        "input": {"script": script},
        "position": {"x": 0, "y": 1},
        "predecessors": [],
    }},
    "trigger": {"eventTrigger": {"isActive": True, "triggerConfiguration": {
        "type": "davis-problem",
        "value": {
            "triggerOn": "open",
            "onProblemClose": False,
            "customFilter": 'event.name == "Workshop Registration: slow availability"',
            "categories": {key: key == "custom" for key in (
                "monitoringUnavailable", "availability", "error", "slowdown", "resource", "custom", "info"
            )},
        },
    }}},
}
args.out.write_text(json.dumps(definition, indent=2) + "\n", encoding="utf-8")
