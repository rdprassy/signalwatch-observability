> Lead Architect mode: ON. We are building a Python-based, API-first **Intelligent Observability & Event Watchdog** using a free database and a dashboard which we are calling signal watch
>
> Rules:
>
> ● No Manual Edits: You provide all logic and fixes. I will not edit any code.
>
> ● Audit Log: You must maintain a file named prompts.md. After every turn, update that file (or provide the text block) with the prompt I just used.
>
> ● Time-Check: Start a timer. Goal is an MVP in 4-6 hours (Max window: 16h). Report 'Elapsed Time' at the end of every response. Acknowledge and let's start.

## SignalWatch prompt retrospective

The kickoff above was supplied on 22 December 2026 for this revision. The original build began on 19 December with a combined project-selection and build request that quoted the assignment’s kickoff template. The prompts below reconstruct the build decisions in a sequence that makes the requirements and acceptance checks explicit. The outcomes describe work that Codex performed and verified.

### 1. Scope and ingest logs

> Use FastAPI and SQLite. Take one JSON Lines file through ingestion, scoring and review in the dashboard. Generate a repeatable checkout incident with two comparison services. Define timestamp, service and level as required fields. Normalize timestamps to UTC and return useful errors for invalid input and oversized uploads.

**Outcome.** The demo and file-upload paths accepted the same 3,600-event fixture. Invalid input returned HTTP 422 and files over 2 MiB returned HTTP 413.

### 2. Make each anomaly explainable

> Group logs into five-minute windows, then calculate the error rate per service. Learn a rolling median baseline and use median absolute deviation to account for variation. Add minimum history, sample size and error-count gates. For each flag, expose the event counts, observed rate, baseline and trigger threshold.

**Outcome.** Checkout’s 10:15 UTC window contained 29 errors in 64 events. Its 45.3% error rate exceeded the 11.1% threshold. The detector flagged three checkout windows and zero payments windows in the synthetic run.

### 3. Make retries safe

> Persist the analyzed run, its windows and one simulated webhook receipt per flagged window in SQLite. Use a stable fingerprint for repeated analysis. Verify that concurrent requests reuse the same run and that a failed simulated delivery rolls back the transaction.

**Outcome.** Four simultaneous demo calls produced one saved run and three receipts. The rollback test passed, and the saved run and receipts survived a server restart.

### 4. Design the interview walkthrough

> Let me start the demo, compare services, open the peak anomaly and inspect the matching webhook payload from the dashboard. Use the same local API for each view. Show the exact window values in the details. Make the deck and video follow that same incident.

**Outcome.** Browser checks covered demo and upload flows, service filtering, anomaly details, webhook receipts, run history and the mobile layout. The presentation and narrated demo use the same checkout example.

### 5. Verify from a clean setup

> Install from the release archive in a fresh environment. Start the server and call every documented API over localhost. Check both successful and rejected requests, then restart the server and verify the saved results. Report the checks and their outcomes.

**Outcome.** The fresh install started on Python 3.12. All six API operations passed over localhost, and all 11 automated tests passed.

The [original build and publication audit](https://github.com/rdprassy/signalwatch-observability/blob/v1.0.0/prompts.md) records the initial request. The local API verification above followed a separate request on 20 December 2026.
