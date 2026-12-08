"""Render tenant-specific dtctl inputs without embedding credentials."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

folder = Path(__file__).resolve().parent
title = "Workshop Registration: slow availability"

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--host", required=True, help="Dynatrace host entity ID")
parser.add_argument("--actor", required=True, help="Dynatrace user UUID for detector execution")
parser.add_argument("--endpoint", required=True, help="Full HTTPS webhook URL")
parser.add_argument("--out", required=True, type=Path)
args = parser.parse_args()
url = urlparse(args.endpoint)
if (not url.hostname or url.scheme != "https" or url.path != "/webhooks/dynatrace"
        or url.username or url.password or url.query or url.fragment):
    parser.error("Expected an HTTPS URL ending in /webhooks/dynatrace")

def dql(name):
    return (folder / name).read_text(encoding="utf-8").replace("__HOST__", args.host).strip()

script = (folder / "deliver.mjs").read_text(encoding="utf-8")
script = script.replace("__QUERY__", json.dumps(dql("collect.dql")))
script = script.replace("__ENDPOINT__", json.dumps(args.endpoint))
workflow = {
    "title": "Workshop Registration Incident Delivery",
    "description": "Deliver correlated browser latency incidents to the workshop inbox.",
    "isPrivate": True,
    "schemaVersion": 3,
    "tasks": {
        "deliver_incident": {
            "name": "deliver_incident",
            "description": "Query Grail and deliver matching requests to the HTTPS receiver",
            "action": "dynatrace.automations:run-javascript",
            "input": {"script": script},
            "position": {"x": 0, "y": 1},
            "predecessors": [],
        }
    },
    "trigger": {"eventTrigger": {
        "isActive": True,
        "triggerConfiguration": {"type": "davis-problem", "value": {
            "triggerOn": "open",
            "onProblemClose": False,
            "customFilter": f'event.name == "{title}"',
            "categories": {category: category == "custom" for category in (
                "monitoringUnavailable", "availability", "error", "slowdown", "resource", "custom", "info"
            )},
        }},
    }},
}
detector = {
    "schemaId": "builtin:davis.anomaly-detectors",
    "scope": "environment",
    "value": {
        "enabled": True,
        "title": title,
        "description": "A browser availability request exceeded the workshop latency threshold.",
        "source": "Workshop Registration incident lab",
        "executionSettings": {"actor": args.actor, "queryOffset": 1},
        "analyzer": {
            "name": "dt.statistics.ui.anomaly_detection.StaticThresholdAnomalyDetectionAnalyzer",
            "input": [{"key": key, "value": value} for key, value in {
                "query": dql("detector.dql"), "threshold": "0", "alertCondition": "ABOVE",
                "alertOnMissingData": "false", "violatingSamples": "1", "slidingWindow": "3",
                "dealertingSamples": "2",
            }.items()],
        },
        "eventTemplate": {"properties": [{"key": key, "value": value} for key, value in {
            "event.name": title, "event.description": "Inspect the workshop Incident Inbox and Flask spans.",
            "event.type": "CUSTOM_ALERT", "dt.davis.allow_merge": "false",
            "dt.smartscape_source.id": args.host,
        }.items()]},
    },
}

args.out.mkdir(parents=True, exist_ok=True)
for name, data in (("workflow", workflow), ("detector", detector)):
    (args.out / (name + ".json")).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
