import { execution } from "@dynatrace-sdk/automation-utils";

const query = __QUERY__;
const endpoint = __ENDPOINT__;
const queryPath = "/platform/storage/query/v1";
const minute = 60_000;

async function readResponse(response, label) {
  if (!response.ok) throw new Error(label + " returned HTTP " + response.status);
  return response.json();
}

async function queryLogs() {
  let result = await readResponse(await fetch(queryPath + "/query:execute", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, requestTimeoutMilliseconds: 5000, pollingPromiseSeconds: 15 }),
  }), "Grail execute");
  for (let i = 0; i < 10 && !result.result && result.requestToken; i++) {
    result = await readResponse(await fetch(queryPath + "/query:poll?request-timeout-milliseconds=5000&request-token=" +
      encodeURIComponent(result.requestToken)), "Grail poll");
  }
  if (!Array.isArray(result.result?.records)) throw new Error("Grail query did not complete: " + result.state);
  return result.result.records;
}

export default async function () {
  const { params = {}, input = {} } = await execution();
  const event = params.event ?? {};
  const problemId = event["display_id"] ?? event["event.id"] ?? event.id ?? input?.problem_id;
  if (!problemId) throw new Error("Missing Dynatrace problem ID");
  const requestId = input?.request_id;
  const problemTime = Date.parse(event["event.start"] ?? event.timestamp);
  if (!requestId && !Number.isFinite(problemTime)) throw new Error("Missing Dynatrace problem start time");
  const rows = (await queryLogs()).filter((row) => {
    if (requestId) return row.request_id === requestId;
    const timestamp = Date.parse(row.timestamp);
    return timestamp >= problemTime - 5 * minute && timestamp <= problemTime + 2 * minute;
  });
  if (!rows.length) throw new Error("No eligible slow request logs found in the last 15 minutes for " + problemId + ". Generate a fresh slow request after recovery.");
  let stored = 0;
  for (const row of rows) {
    const response = await readResponse(await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request_id: row.request_id, receipt: row.receipt, problem_id: problemId }),
    }), "Incident receiver");
    stored += Number(response.stored === true);
  }
  return { problem_id: problemId, matched: rows.length, stored, duplicates: rows.length - stored };
}
