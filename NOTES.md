# User Session Demo · step-by-step notes

## 1. Start the app

From the project directory:

```bash
docker compose up --build --wait
```

Open [http://localhost:8090](http://localhost:8090) and check that the workshop list loads. The container listens on port 8080 and is published to host loopback on 8090. If the project runs on a remote host, keep the loopback binding and use an SSH tunnel for the lab:

```bash
ssh -L 8090:127.0.0.1:8090 ubuntu@YOUR_VM
```

Open the forwarded address from your browser. If you run it locally with `python app.py`, use port 8080 instead.

## 2. Reproduce all three paths

1. Select **Baseline** in **Lab scenario**. Pick a workshop and click **Find available slots**. The response should arrive in roughly 200 ms on the server, plus browser and network time.
2. Select a slot and click **Confirm registration**. Verify that a confirmation appears.
3. Select **Slow availability** and repeat the journey. Watch the "Checking available times…" state for about three seconds.
4. Select **Recovery** and repeat. Availability has returned to the baseline delay.
5. With browser DevTools open, compare the duration of `/api/availability` across modes. The slower request returns HTTP 200 and the same list of times.

The direct scenario links are `/?scenario=baseline`, `/?scenario=slow`, and `/?scenario=recovery`.

## 3. Connect Dynatrace RUM Classic

1. In Dynatrace Hub, open **Agentless monitoring of web applications** and use **Set up**.
2. Create a RUM Classic web application named **Workshop Registration**.
3. Copy the generated **JavaScript tag** into `rum/rum-snippet.html` in the project directory. Include the full tag. The server inserts it in the page head before the application script and the Compose mount makes it readable in the container.
4. Reload the app. Check the browser console for `typeof window.dtrum` and confirm the browser can load the monitoring JavaScript and send RUM beacons. Check that the app shows user action data in Dynatrace.
5. Keep the file local. Git ignores the tenant-specific snippet. The browser RUM tag is the only integration configuration this application reads.

[Agentless RUM Classic setup](https://docs.dynatrace.com/docs/observe/digital-experience-classic/rum-classic/web-applications/initial-setup/set-up-agentless-real-user-monitoring)

## 4. Enable Session Replay Classic

1. Edit the new web application's settings and open the Session Replay section.
2. Enable replay for the lab users and use the appropriate masking settings. This app uses only synthetic training data.
3. If the application is configured for opt-in recording, arrange opt-in through your lab policy before the exercise. This project doesn't switch it on automatically.
4. Refresh the app in a fresh browser session, perform a registration, and check for a replay in **User sessions**.

[Session Replay Classic setup](https://docs.dynatrace.com/docs/observe/digital-experience-classic/session-replay-classic/configure-session-replay-web)

## 5. Generate three distinct groups of sessions

1. Start a fresh browser context for each attempt. Use the same browser and the same workshop for a controlled comparison.
2. Run at least three sessions per scenario for the exercise. For a meaningful p95 comparison, aim for 20 or more per scenario.
3. Finish each journey with **End demo session**. This calls `dtrum.endSession()` when the browser agent is present. Allow time for the results to appear in Dynatrace.
4. The app supplies stable action names such as `Find available slots (slow)` and `Confirm registration (slow)`. Page-load and automatic actions may also appear.

[Classic session timing](https://docs.dynatrace.com/docs/observe/digital-experience-classic/rum-classic/rum-concepts/user-session) · [RUM Classic JavaScript API](https://docs.dynatrace.com/javascriptapi/doc/types/dtrum.html)

## 6. Run the USQL analysis

In User Sessions Classic, select a time range covering the lab, then run:

```sql
SELECT name, COUNT(*) AS "Actions",
       AVG(duration) AS "Average ms",
       PERCENTILE(duration, 95) AS "p95 ms"
FROM useraction
WHERE application = "Workshop Registration"
GROUP BY name
```

Then isolate slow availability actions:

```sql
SELECT name, duration
FROM useraction
WHERE application = "Workshop Registration"
  AND name = "Find available slots (slow)"
  AND duration > 2000
ORDER BY duration DESC
```

Compare availability across the three modes. Check whether confirmation latency moved with it. Durations are in milliseconds. USQL applies to RUM Classic; the newer RUM experience uses DQL over `user.sessions` and `user.events`.

[USQL reference](https://docs.dynatrace.com/docs/observe/digital-experience-classic/rum-classic/session-segmentation/custom-queries-segmentation-and-aggregation-of-session-data) · [USQL to DQL comparison](https://docs.dynatrace.com/docs/platform/upgrade/upgrade-digital-experience-monitoring/upgrade-rum/measurements-analysis-and-operations)

## 7. Use the waterfall and Session Replay

1. Open a slow session and inspect the availability interaction in the waterfall. Look for the `/api/availability` request. If the browser agent lists that fetch under a separate automatic action, inspect the same request in that action or in browser DevTools.
2. Replay the session and identify when the waiting state started and when the slot list appeared.
3. Compare with a baseline session and a recovery session.
4. Write a short finding with the affected action, evidence from the request timing, and the visible user impact. Include one measured slow-versus-baseline comparison.

**Instructor check:** Availability is slow only in the incident mode. Browsing and confirmation have no injected delay. Because the response succeeds, an error-rate chart alone misses this user performance issue.

## 8. Stop the lab

```bash
docker compose down
```

## Verification during project creation

A local Chromium test completed all three registration journeys, including the slow spinner, valid slot selection, confirmation, and the RUM action hooks with a test stub. The measured availability actions were 221 ms (baseline), 3,026 ms (slow), and 319 ms (recovery). The mobile layout, invalid API input, JavaScript syntax, and Compose YAML were also checked. Live Dynatrace ingestion requires the application-specific tag from step 3.

## Deployment on EC2

The lab runs on `softwares` in `/home/ubuntu/user-session-demo`. Compose publishes the workshop container on the VM loopback interface at port 8090. The EC2-only Compose override sets a 192 MiB memory limit, log rotation, and an automatic restart policy.

Use SSH forwarding from your workstation:

```bash
ssh -L 8090:127.0.0.1:8090 ubuntu@13.234.109.70
```

Open [http://localhost:8090](http://localhost:8090) while the tunnel is open.

Dynatrace OneAgent runs on the host in Full-Stack mode. Python monitoring is enabled for this host and a process rule selects the workshop container. After a container restart, OneAgent's Python library appeared in the Gunicorn processes. Dynatrace received the container logs and a backend registration span. This setup covers backend monitoring. For browser actions, USQL, and Session Replay, install the application-specific RUM tag as described above.

For the slow-request workflow and Incident Inbox activities, see the [Incident Lab guide](INCIDENT-LAB.md).
