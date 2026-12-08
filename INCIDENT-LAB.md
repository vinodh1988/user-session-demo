# Workshop Registration Incident Lab

This exercise starts with a slow click in a browser and follows it through the application, OneAgent, Grail, a Dynatrace problem, and a workflow webhook. The Incident Inbox lets you compare immediate browser capture with the eventual Dynatrace delivery using the same request ID.

## Lab setup

| Component | Value in this lab |
| --- | --- |
| EC2 | `softwares`, Ubuntu 24.04, AWS profile `store35`, `ap-south-1` |
| Workshop and Incident Inbox | Host loopback on port `8090`, available through SSH forwarding or authenticated public HTTPS |
| OneAgent host entity | `HOST-FD32B9D92BF0EF98` |
| Dynatrace tenant | `dku71769.apps.dynatrace.com` |
| Detector | Workshop Registration: slow availability |
| Workflow | Workshop Registration Incident Delivery |
| Public ingress | Signed HTTPS webhook and optional authenticated app access through Caddy |
| Storage | SQLite in the Compose incident volume |

### 1. Start or redeploy the app

Install Docker with the Compose plugin. Clone this repository. For the EC2 deployment, run these commands from the checkout as a user with sudo access. Keep any existing deployment override in place. To run the browser-only exercise on a workstation, use `docker compose up --build --wait` and skip the external webhook configuration.

For the full exercise, set DNS to the EC2 public IP. This lab uses `workshop-events.13-234-109-70.sslip.io`. Change the hostname and generated workflow if the public IP changes. Allow inbound TCP 443 for the webhook and certificate issuance, and restrict SSH according to your environment. Confirm that port 443 is available and OneAgent FullStack and container log ingestion are active.

```bash
sudo install -d -m 0750 -o root -g 10001 /etc/user-session-demo
sudo sh -c 'umask 077; test -s /etc/user-session-demo/webhook-token || openssl rand -hex 32 > /etc/user-session-demo/webhook-token'
sudo chown root:10001 /etc/user-session-demo/webhook-token
sudo chmod 0440 /etc/user-session-demo/webhook-token
cat > .env.webhook <<'ENV'
INCIDENT_WEBHOOK_DOMAIN=workshop-events.13-234-109-70.sslip.io
INCIDENT_TOKEN_FILE_PATH=/etc/user-session-demo/webhook-token
ENV
sudo docker compose --env-file .env.webhook -f docker-compose.yml -f compose.ec2.yml -f docker-compose.webhook.yml up --build --wait
curl -fsS http://127.0.0.1:8090/health
```

On a fresh checkout without an EC2 override, omit `-f compose.ec2.yml`. The default Compose file binds the workshop to loopback and stores incidents on a named volume. The webhook override adds Caddy and mounts the secret read-only. With this base deployment, Caddy publishes only the exact HTTPS POST route. Check public access before authorizing external requests.

```bash
BASE=https://workshop-events.13-234-109-70.sslip.io
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/incidents"       # 404
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/webhooks/dynatrace" \
  -H 'Content-Type: application/json' -d '{}'                      # 401
```

### Optional public HTTPS access for the app

The lab on `softwares` uses this option. Open the [Workshop app](https://workshop-events.13-234-109-70.sslip.io/) or [Incident Inbox](https://workshop-events.13-234-109-70.sslip.io/incidents) and enter the lab credentials. The browser prompts on the app and API routes. Dynatrace still uses signed POST requests to the same webhook URL.

To set up another deployment, generate an Argon2id hash using `caddy hash-password --algorithm argon2id`, pipe the password through standard input, and place one line containing the username and hash in a root-owned file readable by the Caddy container. Set `WORKSHOP_AUTH_FILE_PATH` in `.env.webhook` to the absolute path of that file. Keep the credential file outside the checkout.

```bash
sudo docker compose --env-file .env.webhook -f docker-compose.yml \
  -f compose.ec2.yml -f docker-compose.webhook.yml -f docker-compose.public-app.yml \
  up -d --no-deps webhook
```

Omit `-f compose.ec2.yml` on a fresh checkout without that override. On the public HTTPS endpoint, verify that the inbox and read API return 401 without credentials and 200 after login. Verify that unsigned webhook POSTs still return 401.


### 2. Record a baseline, then reproduce the incident

You can use the public HTTPS app with the lab login. For the localhost links in the steps below, open a terminal from your workstation and keep the tunnel running. Use the private key authorized for your EC2 instance.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8090:127.0.0.1:8090 \
  -i /path/to/authorized-key.pem ubuntu@13.234.109.70
```

1. Open [Baseline](http://localhost:8090/?scenario=baseline). Select **Observability fundamentals** and click **Find available slots**. In DevTools → Network, inspect the response time and HTTP status for `/api/availability`.
2. Open the [Incident Inbox](http://localhost:8090/incidents) and select **Browser request**. A healthy baseline normally takes about 200 ms at the server. Compare the existing history before and after the click.
3. Use [Slow scenario](http://localhost:8090/?scenario=slow) in the same workshop tab. Select the same course and click **Find available slots**. The application simulates approximately three seconds of server work and still returns HTTP 200.
4. Refresh the Inbox. Copy the request ID, demo browser session ID, observed time, duration, threshold, scenario, and status. The default threshold is strictly greater than 1,000 ms. The browser measures the full fetch and response-read time, so the displayed duration includes network and application time. It submits one incident for each slow click.
5. Repeat the exercise using [Recovery](http://localhost:8090/?scenario=recovery). Confirm availability responds quickly again and the previously recorded incident remains visible.

The tab stores the demo session ID in sessionStorage so clicks in the same tab share a session across scenario changes. A request ID is generated per availability call. The Inbox is a lab history for the latest 100 records, ordered by receipt time, with a source filter. It shows UTC and browser-local timestamps. Finishing the booking is optional.

### 3. Investigate the backend and the log

In Dynatrace, open the Distributed Tracing app and select the time range around the slow click. Filter for Flask or `/api/availability` on the workshop host. Compare latency in the baseline, slow, and recovery requests. Use timestamp, route, and host to connect the span with the Inbox during this exercise.

For a side-by-side span duration check, run this query in a notebook. Replace the host entity ID for a different deployment. Since the span duration is a DQL duration, dividing by `1ms` gives a numeric value in milliseconds.

```dql
fetch spans, from: -30m
| filter toString(dt.smartscape.host) == "HOST-FD32B9D92BF0EF98"
  and span.name == "GET /api/availability"
| fields start_time, span.name, duration_ms=duration / 1ms, trace.id
| sort start_time desc
| limit 20
```

Paste this DQL into a Dynatrace notebook or use `dtctl query`. It exposes identifiers and duration for analysis while leaving the short-lived webhook receipts out of the result.

```dql
fetch logs, bucket: "default_logs", from: -30m
| filter toString(dt.smartscape.host) == "HOST-FD32B9D92BF0EF98"
  and log.source == "Container Output"
| filter container.name == "user-session-demo-workshop-1"
| fieldsAdd marker=indexOf(content, "{\"event\":\"workshop_slow_request\"")
| filter marker >= 0
| fieldsAdd payload=substring(content, from:marker)
| parse payload, "JSON:entry"
| filter toString(entry[event]) == "workshop_slow_request"
| fields timestamp, request_id=toString(entry[request_id]),
    session_id=toString(entry[session_id]), scenario=toString(entry[scenario]),
    duration_ms=toDouble(entry[duration_ms]), http_status=toLong(entry[http_status])
| sort timestamp desc
```

Match the request ID with the Inbox. To practice log pattern analysis, replace the last line with `| summarize hits=count(), p95_ms=percentile(duration_ms, 95), by:{scenario, http_status}`. This dataset contains above-threshold observations. Use browser timings and service traces for the baseline and recovery comparison.

### 4. Configure Dynatrace delivery

1. Authenticate `dtctl` to the intended environment with permissions to create workflows and anomaly detectors. The detector and workflow actors need Grail Logs and bucket read access. In the Workflows app, open **Settings → Authorization settings** for the workflow actor. Authorize the permissions the task uses, including `app-engine:functions:run`, `storage:logs:read`, and `storage:buckets:read`. If that menu item is missing, open the workflow editor as the workflow actor and select **Run**. Choose **Allow and run** when Dynatrace asks to run workflows on your behalf. The initial manual run can report **Missing Dynatrace problem ID** because it has no problem event attached. Generate a fresh slow request to verify event-triggered delivery. This authorization is distinct from the CLI login.
2. In **Settings → General → External requests**, add only the hostname `workshop-events.13-234-109-70.sslip.io` and keep other entries and enforcement as configured. Test public HTTPS independently with the commands above.
3. Render the two configurations from the repository. Substitute your own monitored host entity ID, authorized actor UUID, and endpoint. Use a fresh output directory. Reuse the existing deployed resources when working against this lab tenant.

```bash
python workflow/build.py \
  --host HOST-FD32B9D92BF0EF98 \
  --actor YOUR_DYNATRACE_ACTOR_UUID \
  --endpoint https://workshop-events.13-234-109-70.sslip.io/webhooks/dynatrace \
  --out /tmp/workshop-workflow
dtctl create workflow -f /tmp/workshop-workflow/workflow.json
dtctl apply -f /tmp/workshop-workflow/detector.json
```

The detector counts matching logs by one-minute interval, alerts above zero with one violating sample in three, uses a three-minute query offset to allow for log ingestion, and recovers after two healthy samples. The private workflow filters for the exact custom problem name and executes at problem opening. Its single JavaScript task queries recent logs, correlates them within five minutes before to two minutes after the problem start, then POSTs request receipts to the receiver. Multiple clicks may share one problem. A later click while a problem stays open still has its browser incident. Use recovery and another problem opening to repeat the automatic delivery exercise.

### 5. Trace the problem through the webhook

1. Start from a recovered detector. Trigger a new slow click and save its request ID. Allow several minutes for log ingestion and detector evaluation.
2. Open **Problems**, filter by **Workshop Registration: slow availability**, and inspect the start time, problem ID, and affected host.
3. Open [the deployed workflow](https://dku71769.apps.dynatrace.com/ui/apps/dynatrace.automations/workflows/129e0f70-1632-4e64-8bb7-314e5fd60032) and view **Executions**. Select the event-triggered execution. Inspect the `deliver_incident` task result for problem ID, matches, rows stored, and duplicates.
4. Open the Inbox, select **Dynatrace problem**, and compare the workflow row with the original browser row. The request ID, session ID, observed time, response time, and status should match. The workflow row has the Dynatrace problem ID. Use the API to compare its later `received_at` with the browser row.
5. Return to Recovery and watch the problem resolve after the detector sees two healthy samples. The workflow is configured on problem opening, so recovery itself does not append a new workflow incident.

```bash
dtctl get wfe --workflow 129e0f70-1632-4e64-8bb7-314e5fd60032 --trigger Event
curl -fsS 'http://127.0.0.1:8090/api/incidents?source=dynatrace'
```

### 6. Inspect the API and repeat delivery

| Route | Body or query | Expected behavior |
| --- | --- | --- |
| `POST /api/incidents` | JSON with matching `event_id` and `request_id`, `session_id`, `scenario`, `duration_ms`, `http_status`. Optional ISO timestamp with offset as `observed_at` | 201 for a new above-threshold browser row, 200 for duplicates, 422 for invalid input |
| `GET /api/incidents` | Optional `source=browser` or `source=dynatrace` | Latest 100 incident rows |
| `POST /webhooks/dynatrace` | JSON with `request_id`, `problem_id`, and `receipt` | 201 for first delivery, 200 for duplicate, 401 for missing or invalid proof, 404 for a missing or expired incident, 503 if the receiver secret is unavailable |

The app emits an HMAC receipt once for each stored browser incident. The workflow reads the receipt out of Grail and keeps it inside the JavaScript task. The receiver verifies it, matches the request to a browser row received in the last 30 minutes, copies fields from that row and adds the problem ID. SQLite deduplicates by source and event ID. Treat raw log access as sensitive because it can expose unexpired request receipts. The server secret stays on the host. An authorized operator with a copy of the bearer secret can also submit a fully populated test incident with a `problem_id`. Do not paste the secret into a ticket, shell transcript, workflow output, or this repository.

To retest a current event without waiting for another detector transition, start the workflow with explicit `problem_id` and `request_id` inputs. Use actual identifiers from the previous activities and a browser entry created within the last 15 minutes. Re-running against the same already delivered ID should report one duplicate and zero stored rows.

```bash
dtctl exec workflow 129e0f70-1632-4e64-8bb7-314e5fd60032 \
  --input '{"problem_id":"ACTUAL_PROBLEM_ID","request_id":"ACTUAL_REQUEST_ID"}' \
  --wait --show-results
```

### 7. Discuss session analysis and replay

The deployed lab provides a synthetic browser session ID. OneAgent observes the Flask spans, while Dynatrace Classic RUM injection is unavailable in the current deployment. The optional Dynatrace session and trace ID columns can stay empty. For a USQL or Session Replay exercise, enable RUM for this app, verify browser beacon delivery and the applicable privacy/recording settings, then correlate a real RUM action with the slow click. The lab’s browser ID and latency data are sufficient for the activities above.

### 8. Troubleshoot and clean up

| Symptom | Check |
| --- | --- |
| Workshop fails to load | Check the SSH tunnel, local port collision, and the workshop health route on the EC2 host |
| Slow click absent from Inbox | Check DevTools for availability duration and the `POST /api/incidents` status. Confirm the effective `INCIDENT_THRESHOLD_MS` and use a localhost browser URL for Web Crypto |
| Browser row exists but no Grail log | Inspect workshop container stdout, OneAgent container log collection, Grail bucket access, filters, and time range |
| Logs exist but no problem | Verify the detector is enabled, the host entity filter matches, and the detector actor can query the Logs bucket. Allow the offset and aggregation time |
| Problem exists but no execution | Verify the workflow is deployed and enabled, with the exact event name and Custom category. Inspect Workflows authorization for the actor |
| Delivery task reports no eligible slow request logs | Check the event start or exact manual request ID against the incident log timestamp. The workflow searches the latest 15 minutes and the receiver accepts receipts for 30 minutes. Generate a fresh slow click after the problem has recovered. |
| Delivery task returns 403 or HTTPS failure | Verify actor authorization and External requests. Check DNS and TCP 443, Caddy certificate availability, and public route behavior |
| Delivery returns 401, 404, or 503 | Check the read-only secret mount and check for freshly ingested source rows. A rotated secret invalidates receipts emitted before rotation |
| Problem ID or session is absent | Filter for the Dynatrace row to see the problem ID. Demo session IDs are present on both rows. Dynatrace RUM fields require browser instrumentation |

To end the exercise, disable the workflow trigger, disable or delete this detector, and remove the external host entry if it was dedicated to the lab. If retiring only public delivery, stop and remove the Caddy service with the webhook Compose override. To preserve history on recreation, retain the incident volume. If intentionally erasing history, export or back it up before removing the named volume. Leave other Compose projects and services alone.

## Deployment verification on 8 December 2026

- A browser test performed baseline, slow, and recovery clicks. Only the slow click created a new incident. Request `2b7cde43-c396-46a0-a516-a6926d844781` recorded **3,142.3 ms** at **05:23:37 IST** with HTTP 200 and demo browser session `1f8f4789-8f85-4742-9aff-9bebf2027529`. OneAgent forwarded the corresponding container log to Grail.
- The detector opened problem `P-2612074` and later closed it after recovery. The problem automatically started execution `d247c11d-8c7d-412c-95e4-ea22674d25ea`. Dynatrace blocked the task at workflow actor authorization before reaching the receiver.
- A separate signed HTTPS test successfully delivered the same request and problem to the deployed receiver at **05:31:52 IST**. The first POST returned 201 and the repeat returned 200 with `stored: false`. The Inbox API returned the same browser duration and session ID with the linked problem ID. This row came from the receiver test.
- The app and proxy passed deployment health checks. With the initial webhook-only deployment, an external request for the Inbox returned 404 and an unsigned POST returned 401. The optional authenticated public deployment later returned 401 for anonymous app requests and 200 for authenticated UI and read API requests. The JavaScript task also passed a mocked Grail polling and delivery test.

### Automatic delivery after actor authorization

- Dynatrace opened problem `P-2612081` and started event execution `51e2d504-16a8-4499-9616-4156bb4776e2`. The task matched **2** slow requests and stored **2** rows. Both rows appeared in the Inbox API at **08:10:18 IST** with their original duration and session ID.
- Manual replay `7e71eba0-2f7d-435a-802f-c47a6d47bd41` matched one of those requests and returned `duplicates: 1` and `stored: 0`.
- OneAgent sometimes combines the JSON incident with a preceding access log line. The detector and workflow now find the JSON marker before parsing. This handles both standalone and combined records.

## Student setup and webhook authentication

Use this section when each student installs a copy of the lab. Each copy gets its own webhook token and incident volume. These commands assume Linux or WSL with the Docker Compose plugin. On Windows with Docker Desktop, enable WSL integration and run the commands inside the Linux distribution.

### A. Start a local receiver

1. Clone this repository and open a terminal in the checkout.
2. Generate a token on the student's computer. The directory permissions and file ownership let the workshop container read the token as group `10001`. Re-running the commands preserves an existing token.

```bash
sudo install -d -m 0750 -o root -g 10001 /etc/user-session-demo
sudo sh -c 'umask 077; test -s /etc/user-session-demo/webhook-token || openssl rand -hex 32 > /etc/user-session-demo/webhook-token'
sudo chown root:10001 /etc/user-session-demo/webhook-token
sudo chmod 0440 /etc/user-session-demo/webhook-token
```

3. On a fresh checkout, create `.env.webhook` with the settings below. If the file already exists, edit the two keys in place. The domain value is present for Compose interpolation. Starting only `workshop` leaves the HTTPS proxy stopped.

```dotenv
INCIDENT_TOKEN_FILE_PATH=/etc/user-session-demo/webhook-token
INCIDENT_WEBHOOK_DOMAIN=workshop.localhost
```

4. Start the workshop service. Its host port is 8090 by default. If another lab is using that port, set `DEMO_PORT` in `.env.webhook` and use that port in the URLs below.

```bash
docker compose --env-file .env.webhook \
  -f docker-compose.yml -f docker-compose.webhook.yml \
  up --build --wait workshop
curl -fsS http://localhost:8090/health
```

### B. Find and use the bearer token in Postman

1. On the computer where you generated the token, read it with `sudo cat /etc/user-session-demo/webhook-token`. Each student uses the value from their own system. Keep it out of Git, screenshots, exported collections, and shared Postman environments.
2. Create a **POST** request for `http://localhost:8090/webhooks/dynatrace`. Select **Authorization → Bearer Token** and paste the token into **Token**. Postman adds the `Authorization: Bearer ...` header.
3. Under **Body**, select **raw → JSON** and send the sample below. The bearer-authenticated route accepts these test fields directly. Use synthetic values for the exercise and choose a new `event_id` for each new record.

```json
{
  "event_id": "student01-test-001",
  "request_id": "student01-request-001",
  "session_id": "student01-demo-session",
  "scenario": "slow",
  "duration_ms": 2500,
  "http_status": 200,
  "problem_id": "LAB-STUDENT01"
}
```

4. Expect `201 Created` with `"stored": true`. Open the [local Incident Inbox](http://localhost:8090/incidents), select **Dynatrace problem**, and find `LAB-STUDENT01`. This is a synthetic problem ID for practicing the receiver.
5. Send the same request again. Expect `200 OK` with `"stored": false`. Try once with **No Auth** and expect `401 Unauthorized`. A `422` means the JSON or latency threshold needs checking. A `503` means the token file was unavailable to the container. Check the mount and permissions.

The bearer token is for inbound webhook tests. If students use the instructor's hosted Inbox or its read API, use the instructor-provided **Basic Auth** username and password instead.

### C. Connect a student receiver to Dynatrace SaaS

1. Deploy the app on a machine reachable by Dynatrace SaaS. Use a DNS hostname, public HTTPS on TCP 443, and the webhook Compose configuration in [Step 1](#1-start-or-redeploy-the-app). If publishing the Inbox as well, use the [authenticated public app configuration](#optional-public-https-access-for-the-app).
2. Replace `INCIDENT_WEBHOOK_DOMAIN` with the student's HTTPS hostname. In Dynatrace **Settings → General → External requests**, add that hostname. Confirm that the student's workshop container logs are collected into Grail by OneAgent.
3. Follow [Step 4](#4-configure-dynatrace-delivery) using the student's monitored host entity ID, detector actor UUID, and `https://<student-hostname>/webhooks/dynatrace`. In a shared tenant, use a distinct name for each student by setting the title in that student's copy of `workflow/build.py`. The generator sets both the detector event name and the matching workflow filter. Use a separate monitored host for each receiver.
4. Trigger a fresh slow browser request and follow [Step 5](#5-trace-the-problem-through-the-webhook). The student's app signs the receipt written to its log. The workflow sends the receipt back to that same app. Leave the bearer token in the student's token file.

## Reference

- [Dynatrace Run JavaScript action](https://docs.dynatrace.com/docs/analyze-explore-automate/workflows/default-workflow-actions/run-javascript-workflow-action)
- [Dynatrace Grail Query API](https://developer.dynatrace.com/develop/platform-services/services/grail-service/)
