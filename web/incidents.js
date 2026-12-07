"use strict";

const source = document.getElementById("source");
const body = document.getElementById("incidents-body");
const message = document.getElementById("incident-status");
let refreshNumber = 0;

function appendCell(row, lines) {
  const cell = row.insertCell();
  lines.filter(Boolean).forEach((text, index) => {
    const line = document.createElement(index === 0 ? "span" : "small");
    line.textContent = text;
    cell.append(line);
  });
}

async function refresh() {
  const refreshId = ++refreshNumber;
  try {
    const url = "/api/incidents?" + new URLSearchParams({source: source.value});
    const response = await fetch(url);
    if (!response.ok) throw new Error("Could not load incidents.");
    const incidents = await response.json();
    if (refreshId !== refreshNumber) return;
    body.replaceChildren();
    for (const incident of incidents) {
      const row = body.insertRow();
      appendCell(row, [new Date(incident.observed_at).toLocaleString(), incident.observed_at]);
      appendCell(row, [incident.source === "browser" ? "Browser request" : "Dynatrace problem"]);
      appendCell(row, [incident.action, incident.scenario + " · HTTP " + incident.http_status]);
      appendCell(row, [incident.duration_ms + " ms", "Threshold " + incident.threshold_ms + " ms"]);
      appendCell(row, [incident.session_id, "Request " + incident.request_id]);
      appendCell(row, [
        incident.problem_id || (incident.trace_id || incident.dynatrace_session_id ? "" : "—"),
        incident.trace_id && "Trace " + incident.trace_id,
        incident.dynatrace_session_id && "RUM session " + incident.dynatrace_session_id,
      ]);
    }
    message.textContent = incidents.length ? "" : "No incidents match this filter.";
  } catch (error) {
    if (refreshId === refreshNumber) message.textContent = error.message;
  }
}

source.addEventListener("change", refresh);
document.getElementById("refresh").addEventListener("click", refresh);
refresh();
setInterval(refresh, 5000);
