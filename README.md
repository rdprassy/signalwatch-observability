# SignalWatch

SignalWatch is the Intelligent Observability & Event Watchdog for the Option 2 take-home challenge. It turns JSON Lines application logs into service health trends, explains unusual error rates, and issues simulated webhook receipts that remain available after a restart.

![SignalWatch showing the synthetic checkout incident](docs/overview.png)

## Run locally

Use Python 3.11 or newer. The dashboard and detector run locally with SQLite.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn signalwatch.main:app --host 127.0.0.1 --port 8000
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. Open [the dashboard](http://127.0.0.1:8000/) and select **Run demo**. Use [the API reference](http://127.0.0.1:8000/docs) or download the [OpenAPI schema](http://127.0.0.1:8000/openapi.json). Swagger UI loads its assets from a CDN. The dashboard, API and raw schema work offline after installation.

## See it work

1. Run the demo to analyze 3,600 synthetic events across checkout, payments and catalog.
2. In **Detected spikes**, open **10:15 UTC**. Checkout logged 29 errors in 64 events, for an error rate of 45.3% against an 11.1% threshold. The model flagged three consecutive checkout windows.
3. In **Webhook deliveries**, open the 10:15 payload. The in-process simulator returned an HTTP 202-style receipt. The payload records the window, baseline and threshold that triggered it.
4. Switch to **payments-api** to see a service with zero spikes. Rerunning the demo reopens a saved analysis with the same three receipts.
5. Import [the sample JSON Lines](examples/checkout-incident.jsonl) to exercise the file-upload path.

Use the [slide outline and speaker notes](docs/presentation.md) and the [live walkthrough and Q&A](docs/interview.md) for the interview. The [submission checklist](docs/submission.md) tracks the remaining candidate steps.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Readiness and SQLite connectivity |
| POST | `/api/runs/demo` | Analyze the deterministic synthetic dataset |
| POST | `/api/runs/import?source=app.jsonl` | Analyze a raw UTF-8 JSON Lines request body |
| GET | `/api/runs?limit=20` | List recent saved analyses |
| GET | `/api/runs/{run_id}` | Retrieve metadata and scored windows |
| GET | `/api/runs/{run_id}/deliveries` | Retrieve simulated payloads and receipts |

```bash
curl -sS -X POST http://127.0.0.1:8000/api/runs/demo

curl -sS -H 'Content-Type: application/x-ndjson' \
  --data-binary @examples/checkout-incident.jsonl \
  'http://127.0.0.1:8000/api/runs/import?source=checkout-incident.jsonl'
```

A fresh analysis returns HTTP `201`. A matching analysis returns `200` with `reused: true`. The API returns `422` for malformed logs, `413` above 2 MiB and `404` for an unknown run. An import accepts up to 25,000 events across up to 25 services.

Each line is one JSON object with a timezone-aware ISO 8601 `timestamp`, a `service` name, and a `level`. Levels are case-insensitive. `ERROR`, `CRITICAL` and `FATAL` count as errors. Extra fields, including log messages, are ignored.

```json
{"timestamp":"2026-01-15T10:15:00Z","service":"checkout-api","level":"ERROR"}
```

## Architecture and detection

```text
JSON Lines → UTC service windows → robust anomaly detector
                                           │
                                           ▼
FastAPI dashboard API ← SQLite run + windows + simulated receipts
```

- **Detector.** For each service, group events into five-minute UTC windows and calculate errors ÷ events. Learn from up to 12 prior eligible windows. A service needs five prior windows before scoring starts.
- **Decision.** The threshold is `min(1, median + max(0.08, 4 × 1.4826 × MAD))`. Flag a window with at least 20 events and five errors when its rate strictly exceeds the threshold. MAD is the median absolute deviation from the historical median. Flagged and low-volume windows stay out of the baseline. Missing intervals stay absent and appear as chart gaps. [NIST on median absolute deviation](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/mad.htm)
- **Persistence.** SQLite stores one immutable snapshot per distinct normalized count series, input kind and model version. A unique fingerprint and one write transaction keep retries from creating duplicate receipts. The default database is `data/signalwatch.sqlite3`. Set `SIGNALWATCH_DB` to use another path.
- **Delivery.** The in-process receiver produces one simulated webhook receipt per flagged window. The transaction saves each payload alongside the analysis. The simulator makes zero network requests.

This MVP scores each batch independently. It assumes the upload contains representative warm-up windows and complete event counts. A persistent change can keep producing alerts because flagged windows stay out of the baseline. Adjacent flags remain separate deliveries. For a production follow-on, group spikes into incidents and calibrate thresholds against reviewed incident history before connecting an on-call channel.

## Verify

```bash
python -m unittest discover -s tests -v
```

The tests cover the synthetic incident, the volume/error guards, independent service baselines, UTC conversion, bad input, concurrent replays, and atomic rollback if the simulator fails. See [prompts.md](prompts.md) for the actual Codex prompt history.
