# Interview walkthrough

## Opening in 30 seconds

“I built SignalWatch, a Python service that turns raw application logs into an observability dashboard. It learns a separate error-rate baseline for each service and flags windows that cross an adaptive threshold. Each flag produces a simulated webhook receipt I can trace back to the exact events and threshold. I chose this project because I could demonstrate the entire workflow with reproducible data.”

## Three-minute live demo

| Time | Action | What to explain |
| --- | --- | --- |
| 0:00–0:35 | Select **Run demo** | The run has 3,600 events across three services. The dashboard starts on checkout, which has 1,536 events across 24 five-minute windows. |
| 0:35–1:15 | Open the **10:15 UTC** spike | There were 29 errors among 64 events. Its 45.3% rate exceeded the 11.1% threshold learned from recent checkout windows. |
| 1:15–1:40 | Switch to **payments-api** | Its baseline comes from its own prior windows. Payments has zero flags in this synthetic run. |
| 1:40–2:20 | Open **Webhook deliveries** and inspect the peak payload | The simulator returned 202. The payload links to the run and records the window start, counts, threshold and rate. |
| 2:20–3:00 | Run the demo again, then open **Run history** or **API reference** | Replaying identical normalized inputs reuses the analysis without adding receipts. The API and browser share the same data. |

## Questions to prepare for

**Where is the AI logic?**  
The detector learns a normal range from unlabeled historical windows using a robust statistical model. Its rolling median estimates the usual error rate and the median absolute deviation estimates normal variation. The warm-up, minimum sample count and minimum margin are explicit guardrails.

**Why score rates rather than raw error counts?**  
A higher request volume can increase the number of errors with no change in the proportion that failed. The rate makes windows more comparable. A minimum of 20 events makes the decision less sensitive to tiny samples.

**Why SQLite?**  
The app is a self-contained, single-instance demo. SQLite gives me a durable store, transaction boundaries and a unique constraint without running a database service. With distributed ingestion and concurrent writers, I would revisit the storage and queue design.

**What happens when a file is retried?**  
The backend hashes the sorted, normalized service-window counts with the input kind and model version. A unique constraint and a single write transaction prevent duplicate analyses and receipts. A replay returns the existing run.

**How would you avoid alert fatigue?**  
Group adjacent flags into a service incident, then send updates under one correlation ID. Calibrate the threshold on labeled incidents and measure precision, incident recall and the time to first flag.

**What is the most important limitation?**  
The baseline resets per file and assumes the warm-up is fairly representative. A sustained change can keep triggering because flagged windows stay out of the baseline. If expected traffic drops to zero, the current detector has no window to score. Coverage monitoring would be a separate signal.

**How did you use the coding agent?**  
Codex implemented the application and uploaded the source after I authorized publication. The prompt log records the actual messages. Before the interview, walk through the demo and run the tests so you can discuss which tradeoffs you would keep or change.
