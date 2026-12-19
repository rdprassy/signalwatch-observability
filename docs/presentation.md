# SignalWatch interview presentation

## 1. SignalWatch

**Intelligent Observability & Event Watchdog**

Presenter cue · “I chose observability because I could demonstrate the whole incident path with repeatable data. The dashboard lets me show the evidence behind a detection.”

---

## 2. The demo finds three checkout spikes

The synthetic run has 3,600 log events, 72 observed windows and three services. At 10:15 UTC, checkout logged 29 errors in 64 events.

- **45.3%** observed error rate
- **11.1%** trigger threshold
- **Three** simulated webhook receipts

Presenter cue · Run the demo, open the 10:15 row and switch to payments to show an unaffected service.

---

## 3. Every finding comes from the same API

**Input** · FastAPI accepts JSON Lines. Python normalizes timestamps to UTC and groups events by service and five-minute window.

**Decision** · The detector learns a threshold per service. Each flagged window triggers the in-process webhook simulator.

**Evidence** · SQLite saves the analysis, windows and webhook receipts in one transaction. The same FastAPI endpoints serve the browser and API clients.

Presenter cue · Use the same demo twice to show that a unique fingerprint reopens the prior run. It prevents duplicate receipts, even when imports arrive concurrently.

---

## 4. The model learns an explainable threshold

Estimate the normal error rate with the median of up to 12 prior eligible windows. Use median absolute deviation (MAD) to estimate how much it varies. Add the larger of eight percentage points or four scaled MADs to the median. Cap the threshold at 100%.

Score after five eligible windows. Flag a rate strictly above threshold when there are at least 20 events and five errors. Exclude spikes and low-volume windows from later history.

Presenter cue · The 10:15 checkout baseline is 3.125%. The eight-point margin takes it to 11.125%. A five-error guard and a volume guard reduce false alerts from tiny samples. [NIST on median absolute deviation](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/mad.htm)

---

## 5. A simulated receipt carries the evidence

The 10:15 payload records the service, window start, event counts, observed rate, baseline and threshold. The in-process webhook simulator accepts it with a synthetic HTTP 202 receipt.

Presenter cue · Open the delivery payload and connect its values back to the chart. The receipt records simulator acceptance inside this application.

---

## 6. Next step for production

This batch MVP assumes representative warm-up data and complete counts. A sustained shift can keep triggering alerts because the model excludes flagged windows from learning. Centralized ingestion, incident grouping and calibration on reviewed data would come before real paging.

Presenter cue · “I would measure precision and incident recall on historical windows, then group adjacent detections to reduce paging noise before I connected an on-call system.”
