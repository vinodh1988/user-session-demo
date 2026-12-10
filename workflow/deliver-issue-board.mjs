import { execution } from "@dynatrace-sdk/automation-utils";
import { credentialVaultEntriesClient } from "@dynatrace-sdk/client-credential-vault";

export default async function () {
  const { params = {}, input } = await execution();
  const event = params.event ?? {};
  const title = "Workshop Registration: slow availability";
  if (event["event.name"] && event["event.name"] !== title) throw new Error("Unexpected problem event");
  const externalId = event.display_id ?? event["event.id"] ?? input?.problem_id;
  if (typeof externalId !== "string" || !externalId.trim()) throw new Error("Missing problem ID");
  const root = event["root_cause.smartscape_entity"];
  const entityType = typeof root?.type === "string" ? root.type.toUpperCase() : "";
  const analysis = /^[A-Z][A-Z0-9_]{0,49}$/.test(entityType)
    ? { source: "davis", entityType }
    : { source: "workshop-simulation" };
  const entry = await credentialVaultEntriesClient.getCredentialVaultEntryDetails({ entryId: __VAULT_ENTRY__ });
  if (!entry.username || !entry.password) throw new Error("Webhook Basic credential unavailable");
  const response = await fetch(__ENDPOINT__, {
    method: "POST",
    redirect: "error",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Basic " + btoa(entry.username + ":" + entry.password),
    },
    body: JSON.stringify({ externalId, title, service: "Workshop Registration", analysis }),
  });
  if (!response.ok) throw new Error("Issue board returned HTTP " + response.status);
  const receipt = await response.json();
  return { externalId, created: receipt.created, status: receipt.issue.status };
}
