# User Session Demo

A workshop registration app for a Dynatrace RUM Classic, USQL, and Session Replay exercise. The availability endpoint supports three lab modes. Baseline and recovery wait 200 ms. Slow availability waits three seconds and returns the same slots.

## Run the app

Requires Docker with Compose v2.

```bash
docker compose up --build --wait
```

Open [http://localhost:8090](http://localhost:8090). If port 8090 is in use, set `DEMO_PORT` in the shell before starting Compose. To stop the project, run `docker compose down`.

To run without Docker, use Python 3.10 or newer:

```bash
python -m pip install Flask==3.1.3
python app.py
```

Open [http://localhost:8080](http://localhost:8080) for that mode.

The Docker image runs Flask under Gunicorn. Flask is a supported Dynatrace OneAgent technology.

See [NOTES.md](NOTES.md) for the full setup, monitoring configuration, learner workflow, and verification. The registration uses synthetic workshop data. Confirmations are generated for practice and do not reserve real places or collect contact details.

## Incident workflow lab

Follow the [Incident Lab guide](INCIDENT-LAB.md) for the browser latency exercise, OneAgent and Grail investigation, Dynatrace problem trigger, HTTPS delivery, and recovery.

For a class where each student installs the app, use the [student setup and webhook authentication instructions](INCIDENT-LAB.md#student-setup-and-webhook-authentication).
