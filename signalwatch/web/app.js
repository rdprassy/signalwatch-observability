"use strict";

const $ = (id) => document.getElementById(id);
const state = { analysis: null, deliveries: [], runs: [], service: null, chart: null, request: 0 };
const pages = { overview: "Overview", deliveries: "Webhook deliveries", runs: "Run history" };
const number = new Intl.NumberFormat("en-US");
const clock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const date = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", day: "2-digit", month: "short", year: "numeric",
});
const labels = { spike: "Spike", normal: "Normal", warming_up: "Warming up", low_volume: "Low volume" };
let toastTimer;

function el(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function pct(frac) {
  return frac === null ? "–" : `${(100 * frac).toFixed(1)}%`;
}

function time(iso) {
  return clock.format(new Date(iso));
}

function dateTime(iso) {
  return `${date.format(new Date(iso))}, ${time(iso)} UTC`;
}

function range(run) {
  const first = date.format(new Date(run.started_at));
  const last = date.format(new Date(run.ended_at));
  if (first === last) return `${first} · ${time(run.started_at)}–${time(run.ended_at)} UTC`;
  return `${dateTime(run.started_at)} to ${dateTime(run.ended_at)}`;
}

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `Request returned HTTP ${response.status}.`);
  }
  return body;
}

function notify(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 5000);
}

function showPage() {
  const hash = location.hash.slice(1);
  const name = Object.hasOwn(pages, hash) ? hash : "overview";
  for (const key of Object.keys(pages)) {
    $(key).hidden = name !== key;
    const link = document.querySelector(`nav a[href="#${key}"]`);
    if (name === key) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  $("crumb").textContent = pages[name];
  if (name === "overview") requestAnimationFrame(drawChart);
}

async function refreshHistory() {
  state.runs = await api("/api/runs?limit=50");
  displayRuns();
}

async function loadRun(run) {
  const request = ++state.request;
  const [analysis, deliveries] = await Promise.all([
    api(`/api/runs/${run.id}`), api(`/api/runs/${run.id}/deliveries`),
  ]);
  if (request !== state.request) return;
  state.analysis = analysis;
  state.deliveries = deliveries;
  const services = [...new Set(analysis.windows.map((window) => window.service))].sort();
  const spiking = analysis.windows.find((window) => window.status === "spike");
  state.service = spiking?.service ?? services[0];
  const options = services.map((service) => el("option", service));
  $("service").replaceChildren(...options);
  $("service").value = state.service;
  $("source").textContent = analysis.run.source;
  $("source").title = analysis.run.source;
  $("range").textContent = range(analysis.run);
  $("run-kind").textContent = analysis.run.kind === "demo" ? "Synthetic demo" : "Imported logs";
  $("run-kind").hidden = false;
  $("empty-state").hidden = true;
  $("overview-data").hidden = false;
  displayOverview();
  displayDeliveries();
}

function currentWindows() {
  return state.analysis?.windows.filter((window) => window.service === state.service) ?? [];
}

function displayOverview() {
  const windows = currentWindows();
  const events = windows.reduce((sum, window) => sum + window.events, 0);
  const errors = windows.reduce((sum, window) => sum + window.errors, 0);
  const spikes = windows.filter((window) => window.status === "spike").sort((a, b) => b.rate - a.rate);
  $("metric-events").textContent = number.format(events);
  $("metric-rate").textContent = pct(errors / events);
  $("metric-errors").textContent = `${number.format(errors)} error events`;
  $("metric-spikes").textContent = number.format(spikes.length);
  $("metric-deliveries").textContent = number.format(state.deliveries.filter(
    (delivery) => delivery.service === state.service && delivery.receipt.accepted,
  ).length);
  const scored = windows.filter((window) => window.threshold !== null).length;
  $("chart-note").textContent = `${number.format(scored)} of ${number.format(windows.length)} observed windows scored`;
  $("spike-count").textContent = number.format(spikes.length);
  $("incidents").replaceChildren();
  if (!spikes.length) {
    $("incidents").append(el("p", "No spikes flagged for this service.", "empty-copy"));
  }
  for (const window of spikes) {
    const row = el("button", undefined, "incident-row");
    const mark = el("span", "!", "incident-icon");
    mark.setAttribute("aria-hidden", "true");
    const description = el("span");
    description.append(
      el("strong", `${time(window.start)} UTC`),
      el("small", `${number.format(window.errors)} of ${number.format(window.events)} events`),
    );
    row.type = "button";
    row.setAttribute("aria-label", `Inspect spike at ${dateTime(window.start)}, ${pct(window.rate)} error rate`);
    row.append(mark, description, el("span", pct(window.rate), "incident-rate"));
    row.addEventListener("click", () => showIncident(window));
    $("incidents").append(row);
  }
  $("chart").setAttribute("aria-label", `Error rate and threshold for ${state.service}. ${scored} scored windows and ${spikes.length} spikes. View window data for exact values.`);
  $("chart-tip").hidden = true;
  drawChart();
}

function table(headings, rows, numeric = []) {
  const result = el("table");
  const head = el("thead");
  const header = el("tr");
  headings.forEach((label, index) => {
    const heading = el("th", label, numeric.includes(index) ? "num" : "");
    heading.scope = "col";
    header.append(heading);
  });
  head.append(header);
  const body = el("tbody");
  for (const row of rows) {
    const line = el("tr");
    row.forEach((value, index) => {
      const cell = el("td", undefined, numeric.includes(index) ? "num" : "");
      cell.append(value);
      line.append(cell);
    });
    body.append(line);
  }
  result.append(head, body);
  return result;
}

function action(label, handler) {
  const result = el("button", label, "text-button");
  result.type = "button";
  result.addEventListener("click", handler);
  return result;
}

function displayDeliveries() {
  const panel = $("delivery-content");
  panel.replaceChildren();
  if (!state.deliveries.length) {
    panel.append(el("p", "There are no simulated receipts for this run.", "empty-copy"));
    return;
  }
  panel.append(el("p", `${state.analysis.run.source} · ${state.deliveries.length} simulated deliveries`, "table-context"));
  panel.append(table(["Service", "Spike window", "Receipt", "Details"], state.deliveries.map((record) => [
    record.service, dateTime(record.window_start),
    el("span", `${record.status_code} Accepted`, "pill pill-green"),
    action("Inspect payload ↗", () => showDelivery(record)),
  ])));
}

function displayRuns() {
  const panel = $("run-content");
  panel.replaceChildren();
  if (!state.runs.length) {
    panel.append(el("p", "Run the demo or import a file to start your history.", "empty-copy"));
    return;
  }
  panel.append(table(["Run", "Source", "Analyzed", "Events", "Spikes", "Action"], state.runs.map((run) => [
    run.source, run.kind === "demo" ? "Synthetic demo" : "Import",
    dateTime(run.created_at), number.format(run.events), number.format(run.spikes),
    action("Open run ↗", async () => {
      try {
        await loadRun(run);
        location.hash = "overview";
      } catch (error) {
        notify(error.message);
      }
    }),
  ]), [3, 4]));
}

function details(title, subtitle, ...sections) {
  $("detail-title").textContent = title;
  $("detail-subtitle").textContent = subtitle;
  $("detail-body").replaceChildren(...sections);
  $("detail-dialog").showModal();
}

function showIncident(window) {
  const metrics = el("div", undefined, "detail-metrics");
  for (const [label, value] of [
    ["Observed error rate", pct(window.rate)],
    ["Expected baseline", pct(window.baseline)],
    ["Trigger threshold", pct(window.threshold)],
  ]) {
    const metric = el("div", label);
    metric.append(el("strong", value));
    metrics.append(metric);
  }
  const record = state.deliveries.find((item) => item.service === window.service && item.window_start === window.start);
  const why = `${window.errors} of ${window.events} events were errors. The observed rate exceeded the threshold learned from ${window.history} eligible prior windows.`;
  const receipt = record ? `Webhook simulator returned HTTP ${record.status_code}. Find the payload in Webhook deliveries.` : "";
  details(`Spike in ${window.service}`, dateTime(window.start), metrics,
    el("p", why, "dialog-copy"), el("p", receipt, "dialog-copy"));
}

function showDelivery(record) {
  details("Simulated webhook delivery", `${record.service} · ${dateTime(record.window_start)}`,
    el("p", `${record.status_code} Accepted by ${record.destination}`, "dialog-copy"),
    el("pre", JSON.stringify(record.payload, null, 2), "json-view"),
    el("h2", "Receiver receipt"),
    el("pre", JSON.stringify(record.receipt, null, 2), "json-view"));
}

function showWindows() {
  const windows = currentWindows();
  const heading = el("p", undefined, "dialog-copy");
  const container = el("div", undefined, "dialog-table");
  const controls = el("div", undefined, "dialog-actions");
  const pageSize = 100;
  let offset = 0;
  const previous = action("← Previous", () => { offset -= pageSize; render(); });
  const next = action("Next →", () => { offset += pageSize; render(); });
  controls.append(previous, next);
  function render() {
    const page = windows.slice(offset, offset + pageSize);
    heading.textContent = `Windows ${offset + 1}–${offset + page.length} of ${number.format(windows.length)}`;
    previous.disabled = offset === 0;
    next.disabled = offset + pageSize >= windows.length;
    container.replaceChildren(table(["Window start", "Events", "Error rate", "Threshold", "Result"],
      page.map((window) => [dateTime(window.start), number.format(window.events),
        pct(window.rate), pct(window.threshold), labels[window.status]]), [1, 2, 3]));
    container.scrollTop = 0;
  }
  render();
  details("Observed windows", state.service, heading, container, controls);
}

function drawChart() {
  const windows = currentWindows();
  const canvas = $("chart");
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!windows.length || !width || !height) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = width * dpr;
  canvas.height = height * dpr;
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  const left = 42;
  const right = width - 13;
  const top = 17;
  const bottom = height - 28;
  const first = Date.parse(windows[0].start);
  const span = Date.parse(windows.at(-1).start) - first;
  const peak = windows.reduce((max, point) => Math.max(max, point.rate, point.threshold ?? 0), 0);
  const max = Math.min(1, Math.max(.10, Math.ceil((peak + .02) * 10) / 10));
  const x = (stamp) => span ? left + (Date.parse(stamp) - first) / span * (right - left) : (left + right) / 2;
  const y = (rate) => bottom - rate / max * (bottom - top);
  const points = windows.map((window) => ({ ...window, x: x(window.start), y: y(window.rate) }));
  const gradient = ctx.createLinearGradient(0, top, 0, bottom);
  gradient.addColorStop(0, "#e5deff");
  gradient.addColorStop(1, "#faf9ff");

  ctx.font = '11px "Avenir Next", system-ui, sans-serif';
  ctx.textBaseline = "middle";
  ctx.textAlign = "right";
  for (let i = 0; i <= 5; i++) {
    const rate = max * i / 5;
    const line = y(rate);
    ctx.strokeStyle = "#ebedf5";
    ctx.beginPath();
    ctx.moveTo(left, line);
    ctx.lineTo(right, line);
    ctx.stroke();
    ctx.fillStyle = "#566682";
    ctx.fillText(`${Math.round(rate * 100)}%`, left - 7, line);
  }

  const gap = (a, b) => !a || Date.parse(b.start) - Date.parse(a.start) !== 300000;
  const segments = [];
  for (const [index, point] of points.entries()) {
    if (gap(points[index - 1], point)) segments.push([]);
    segments.at(-1).push(point);
  }

  ctx.fillStyle = "#fff1f4";
  const band = span ? Math.max(7, Math.min(33, 285000 / span * (right - left))) : 20;
  for (const point of points.filter((item) => item.status === "spike")) {
    const from = Math.max(left, point.x - band / 2);
    const to = Math.min(right, point.x + band / 2);
    ctx.fillRect(from, top, to - from, bottom - top);
  }
  for (const segment of segments) {
    if (segment.length < 2) continue;
    ctx.beginPath();
    ctx.moveTo(segment[0].x, bottom);
    for (const point of segment) ctx.lineTo(point.x, point.y);
    ctx.lineTo(segment.at(-1).x, bottom);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();
  }

  function plot(key, color, lineWidth, dash = []) {
    ctx.beginPath();
    ctx.setLineDash(dash);
    ctx.lineWidth = lineWidth;
    ctx.lineJoin = "round";
    ctx.strokeStyle = color;
    for (const segment of segments) {
      let penDown = false;
      for (const point of segment) {
        if (point[key] === null) {
          penDown = false;
          continue;
        }
        if (penDown) ctx.lineTo(point.x, y(point[key]));
        else ctx.moveTo(point.x, y(point[key]));
        penDown = true;
      }
    }
    ctx.stroke();
    ctx.setLineDash([]);
  }
  plot("threshold", "#806bdc", 1.7, [5, 5]);
  plot("rate", "#5c48d8", 2.3);
  for (const point of points) {
    const spike = point.status === "spike";
    ctx.beginPath();
    ctx.arc(point.x, point.y, spike ? 4.7 : 2, 0, Math.PI * 2);
    ctx.fillStyle = spike ? "#d24666" : "#5c48d8";
    ctx.fill();
    if (spike) {
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = "white";
      ctx.stroke();
    }
  }

  ctx.textAlign = "center";
  ctx.fillStyle = "#566682";
  const tickCount = span ? (width > 490 ? 6 : 4) : 1;
  for (let i = 0; i < tickCount; i++) {
    const offset = span ? i / (tickCount - 1) * span : 0;
    const rounded = first + Math.round(offset / 300000) * 300000;
    const duplicateInterval = span && i > 0 && rounded === first + Math.round((i - 1) / (tickCount - 1) * span / 300000) * 300000;
    if (!duplicateInterval) {
      const stamp = new Date(rounded).toISOString();
      const tick = span > 86400000 ? `${stamp.slice(5, 10)} ${time(stamp)}` : time(stamp);
      ctx.fillText(tick, Math.max(34, Math.min(width - 35, x(stamp))), bottom + 16);
    }
  }
  state.chart = { points, left, right, top, bottom };
}

$("chart").addEventListener("pointermove", (event) => {
  if (!state.chart) return;
  const { points, left, right, top, bottom } = state.chart;
  const bounds = $("chart").getBoundingClientRect();
  const x = event.clientX - bounds.left;
  const tip = $("chart-tip");
  if (x < left - 9 || x > right + 9 || event.clientY - bounds.top < top || event.clientY - bounds.top > bottom) {
    tip.hidden = true;
    return;
  }
  const point = points.reduce((nearest, candidate) => Math.abs(candidate.x - x) < Math.abs(nearest.x - x) ? candidate : nearest);
  tip.textContent = `${dateTime(point.start)}\nObserved ${pct(point.rate)} · Threshold ${pct(point.threshold)}\n${labels[point.status]}`;
  tip.hidden = false;
  tip.style.left = `${Math.min(bounds.width - tip.offsetWidth, Math.max(0, point.x + 10))}px`;
  tip.style.top = `${Math.max(2, point.y - tip.offsetHeight - 8)}px`;
});
$("chart").addEventListener("pointerleave", () => { $("chart-tip").hidden = true; });

for (const button of document.querySelectorAll(".demo-trigger")) {
  button.addEventListener("click", async () => {
    const buttons = document.querySelectorAll(".demo-trigger");
    buttons.forEach((trigger) => { trigger.disabled = true; });
    try {
      const result = await api("/api/runs/demo", { method: "POST" });
      await Promise.all([loadRun(result.run), refreshHistory()]);
      location.hash = "overview";
      notify(result.reused ? "Reopened the saved checkout demo." : "Checkout demo analyzed. Simulated receipts are ready.");
    } catch (error) {
      notify(error.message);
    } finally {
      buttons.forEach((trigger) => { trigger.disabled = false; });
    }
  });
}
for (const id of ["import-open", "empty-import"]) {
  $(id).addEventListener("click", () => {
    $("import-error").hidden = true;
    $("import-dialog").showModal();
  });
}
for (const button of document.querySelectorAll(".close-dialog")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}
$("import-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = $("log-file").files[0];
  if (!file) return;
  $("import-error").hidden = true;
  $("import-submit").disabled = true;
  try {
    if (file.size > 2 * 1024 * 1024) throw new Error("The log file exceeds 2 MiB.");
    const result = await api(`/api/runs/import?source=${encodeURIComponent(file.name.slice(0, 100))}`, {
      method: "POST", body: file, headers: { "Content-Type": "application/x-ndjson" },
    });
    await Promise.all([loadRun(result.run), refreshHistory()]);
    $("import-dialog").close();
    $("import-form").reset();
    location.hash = "overview";
    notify(result.reused ? "Reopened an analysis with the same event counts." : "Logs analyzed and saved.");
  } catch (error) {
    $("import-error").textContent = error.message;
    $("import-error").hidden = false;
  } finally {
    $("import-submit").disabled = false;
  }
});

$("service").addEventListener("change", (event) => {
  state.service = event.target.value;
  displayOverview();
});
$("windows-open").addEventListener("click", showWindows);
$("go-deliveries").addEventListener("click", () => { location.hash = "deliveries"; });
$("model-link").addEventListener("click", () => details(
  "Detection model", "Rolling median and median absolute deviation",
  el("p", "Each service has its own baseline. The model learns from up to 12 prior eligible five-minute windows and needs at least five to start scoring.", "dialog-copy"),
  el("p", "The threshold is the median plus the larger of 8 percentage points or 4 × 1.4826 × MAD, capped at 100%. A spike needs 20 events, five errors and an error rate strictly above the threshold.", "dialog-copy"),
  el("p", "Flagged and low-volume windows stay out of the history. Missing windows appear as chart gaps. Each analysis learns from the uploaded file or demo run.", "dialog-copy"),
));
addEventListener("hashchange", showPage);
new ResizeObserver(drawChart).observe($("chart-wrap"));
showPage();
displayDeliveries();
displayRuns();
(async () => {
  try {
    await api("/api/health");
    $("health-text").textContent = "API connected";
    $("health-dot").classList.add("online");
    await refreshHistory();
    if (state.runs.length && !state.request) await loadRun(state.runs[0]);
  } catch (error) {
    $("health-text").textContent = "API unreachable";
    $("health-dot").classList.add("offline");
    notify(error.message);
  } finally {
    $("empty-state").hidden = Boolean(state.analysis);
  }
})();
