"use strict";

const byId = (id) => document.getElementById(id);
const scenario = byId("scenario");
const availability = byId("availability");
const slotSelector = byId("slot-selector");
const status = byId("booking-status");
let selected = null;
let formRevision = 0;
const threshold = Number(document.body.dataset.incidentThreshold);
const sessionKey = "workshop-demo-session";
if (!sessionStorage.getItem(sessionKey)) sessionStorage.setItem(sessionKey, crypto.randomUUID());
const sessionId = sessionStorage.getItem(sessionKey);

const requestedScenario = new URL(location.href).searchParams.get("scenario");
if (["baseline", "slow", "recovery"].includes(requestedScenario)) {
  scenario.value = requestedScenario;
}

function resetBooking() {
  formRevision += 1;
  status.textContent = "";
  byId("wait").classList.add("hidden");
  slotSelector.classList.add("hidden");
  byId("confirmation").classList.add("hidden");
  availability.disabled = !selected;
  byId("confirm").disabled = false;
}

async function tracked(name, task) {
  const rum = window.dtrum;
  const action = typeof rum?.enterAction === "function" ? rum.enterAction(name) : null;
  try {
    return await task();
  } finally {
    if (typeof action === "number" && action >= 0) rum.leaveAction(action, Date.now());
  }
}

async function json(url, options) {
  const response = await fetch(url, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "The request failed.");
  return body;
}

function renderWorkshop(workshop) {
  const item = document.createElement("article");
  item.className = "card";
  const info = document.createElement("div");
  const title = document.createElement("h3");
  title.textContent = workshop.title;
  const summary = document.createElement("p");
  summary.textContent = workshop.description;
  const details = document.createElement("p");
  details.className = "meta";
  details.textContent = workshop.track + " · " + workshop.duration;
  info.append(title, summary, details);
  const button = document.createElement("button");
  button.type = "button";
  button.className = "secondary";
  button.textContent = "Select";
  button.setAttribute("aria-label", "Select " + workshop.title);
  button.setAttribute("aria-pressed", "false");
  button.addEventListener("click", () => {
    selected = workshop;
    byId("selected-title").textContent = workshop.title;
    document.querySelectorAll(".card").forEach((card) => {
      const active = card === item;
      card.classList.toggle("selected", active);
      card.querySelector("button").setAttribute("aria-pressed", String(active));
    });
    resetBooking();
  });
  item.append(info, button);
  return item;
}

function renderSlot(slot) {
  const label = document.createElement("label");
  const radio = document.createElement("input");
  radio.type = "radio";
  radio.name = "slot";
  radio.value = slot;
  radio.required = true;
  label.append(radio, document.createTextNode(slot));
  return label;
}

scenario.addEventListener("change", () => {
  const url = new URL(location.href);
  url.searchParams.set("scenario", scenario.value);
  history.replaceState(null, "", url);
  resetBooking();
});

availability.addEventListener("click", async () => {
  if (!selected) return;
  resetBooking();
  const revision = formRevision;
  const mode = scenario.value;
  const params = new URLSearchParams({ workshop: selected.id, scenario: mode });
  availability.disabled = true;
  status.textContent = "Checking available times…";
  byId("wait").classList.remove("hidden");
  try {
    await tracked("Find available slots (" + mode + ")", async () => {
      const requestId = crypto.randomUUID();
      const started = performance.now();
      const response = await fetch("/api/availability?" + params);
      const data = await response.json();
      const duration = performance.now() - started;
      if (duration > threshold) {
        json("/api/incidents", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            event_id: requestId,
            request_id: requestId,
            session_id: sessionId,
            scenario: mode,
            observed_at: new Date().toISOString(),
            duration_ms: duration,
            http_status: response.status,
          }),
        }).catch(() => console.warn("Could not record the performance incident."));
      }
      if (!response.ok) throw new Error(data.error || "The request failed.");
      if (revision !== formRevision) return;
      byId("slots").replaceChildren(...data.slots.map(renderSlot));
      slotSelector.classList.remove("hidden");
      status.textContent = "Choose a time to continue.";
    });
  } catch (error) {
    if (revision === formRevision) status.textContent = error.message;
  } finally {
    if (revision === formRevision) {
      availability.disabled = false;
      byId("wait").classList.add("hidden");
    }
  }
});

byId("registration").addEventListener("submit", async (event) => {
  event.preventDefault();
  const revision = formRevision;
  const mode = scenario.value;
  const slot = new FormData(event.currentTarget).get("slot");
  byId("confirm").disabled = true;
  try {
    await tracked("Confirm registration (" + mode + ")", async () => {
      const result = await json("/api/registrations", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({workshop: selected.id, slot}),
      });
      if (revision !== formRevision) return;
      slotSelector.classList.add("hidden");
      status.textContent = "";
      const confirmation = byId("confirmation");
      confirmation.textContent = result.workshop + " at " + result.slot + " IST confirmed. Reference " + result.reference + ".";
      confirmation.classList.remove("hidden");
    });
  } catch (error) {
    if (revision === formRevision) status.textContent = error.message;
  } finally {
    if (revision === formRevision) byId("confirm").disabled = false;
  }
});

byId("end-session").addEventListener("click", () => {
  if (typeof window.dtrum?.endSession === "function") {
    window.dtrum.endSession();
    status.textContent = "Demo session ended.";
  } else {
    status.textContent = "Dynatrace RUM is not connected for this deployment.";
  }
});

tracked("Browse workshops", async () => {
  const workshops = await json("/api/workshops");
  byId("workshops").replaceChildren(...workshops.map(renderWorkshop));
  byId("catalog-status").textContent = "";
}).catch((error) => {
  byId("catalog-status").textContent = error.message;
});
