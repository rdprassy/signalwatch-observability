"""Store immutable analysis runs and simulated deliveries in SQLite."""

from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .detector import MODEL_VERSION, parse_logs, score

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL,
    kind TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    events INTEGER NOT NULL,
    errors INTEGER NOT NULL,
    services INTEGER NOT NULL,
    spikes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS windows (
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    service TEXT NOT NULL,
    start TEXT NOT NULL,
    events INTEGER NOT NULL,
    errors INTEGER NOT NULL,
    rate REAL NOT NULL,
    baseline REAL,
    threshold REAL,
    history INTEGER NOT NULL,
    status TEXT NOT NULL,
    PRIMARY KEY (run_id, service, start)
);
CREATE TABLE IF NOT EXISTS deliveries (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    service TEXT NOT NULL,
    window_start TEXT NOT NULL,
    delivered_at TEXT NOT NULL,
    destination TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    payload TEXT NOT NULL,
    receipt TEXT NOT NULL,
    UNIQUE (run_id, service, window_start),
    FOREIGN KEY (run_id, service, window_start) REFERENCES windows(run_id, service, start)
);
CREATE INDEX IF NOT EXISTS runs_recent ON runs(created_at DESC, id DESC);
"""

RUN_FIELDS = "id, source, kind, model, created_at, started_at, ended_at, events, errors, services, spikes"
WINDOW_FIELDS = "service, start, events, errors, rate, baseline, threshold, history"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def receive_webhook(payload: dict) -> tuple[int, dict]:
    """The in-process webhook receiver. It returns a simulated HTTP receipt."""
    return 202, {"accepted": True, "event_id": payload["id"], "transport": "simulation"}


class Store:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)

    def save(self, raw: bytes, source: str, kind: str) -> tuple[dict, bool]:
        buckets = parse_logs(raw)
        fingerprint = hashlib.sha256(json.dumps(
            [MODEL_VERSION, kind, [asdict(bucket) for bucket in buckets]], separators=(",", ":"),
        ).encode()).hexdigest()
        windows = score(buckets)
        spikes = [window for window in windows if window.status == "spike"]
        run = {
            "id": uuid4().hex,
            "source": source,
            "kind": kind,
            "model": MODEL_VERSION,
            "created_at": now(),
            "started_at": windows[0].start,
            "ended_at": windows[-1].start,
            "events": sum(window.events for window in windows),
            "errors": sum(window.errors for window in windows),
            "services": len({window.service for window in windows}),
            "spikes": len(spikes),
        }
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                f"SELECT {RUN_FIELDS} FROM runs WHERE fingerprint = ?", (fingerprint,),
            ).fetchone()
            if existing:
                return dict(existing), False
            db.execute(f"""
                INSERT INTO runs ({RUN_FIELDS}, fingerprint)
                VALUES (:id, :source, :kind, :model, :created_at, :started_at,
                        :ended_at, :events, :errors, :services, :spikes, :fingerprint)
            """, {**run, "fingerprint": fingerprint})
            db.executemany(f"""
                INSERT INTO windows (run_id, {WINDOW_FIELDS}, status)
                VALUES (:run_id, :service, :start, :events, :errors, :rate,
                        :baseline, :threshold, :history, :status)
            """, ({"run_id": run["id"], **asdict(window)} for window in windows))
            for window in spikes:
                self._deliver(db, run["id"], asdict(window))
        return run, True

    def _deliver(self, db, run_id: str, window: dict):
        event_id = uuid4().hex
        delivered = now()
        payload = {
            "id": event_id, "type": "error_rate.spike", "run_id": run_id,
            "occurred_at": window["start"], "data": window,
        }
        status, receipt = receive_webhook(payload)
        db.execute("""
            INSERT INTO deliveries
            (id, run_id, service, window_start, delivered_at, destination, status_code, payload, receipt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            event_id, run_id, window["service"], window["start"], delivered,
            "simulator://incident-webhook", status, json.dumps(payload), json.dumps(receipt),
        ))

    def runs(self, limit: int) -> list[dict]:
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                f"SELECT {RUN_FIELDS} FROM runs ORDER BY created_at DESC, id DESC LIMIT ?", (limit,),
            )]

    def get(self, run_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute(f"SELECT {RUN_FIELDS} FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            windows = db.execute(f"""
                SELECT {WINDOW_FIELDS}, status FROM windows
                WHERE run_id = ? ORDER BY start, service
            """, (run_id,))
            return {"run": dict(row), "windows": [dict(window) for window in windows]}

    def deliveries(self, run_id: str) -> list[dict] | None:
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone():
                return None
            rows = db.execute("""
                SELECT id, service, window_start, delivered_at, destination, status_code, payload, receipt
                FROM deliveries WHERE run_id = ? ORDER BY window_start, service
            """, (run_id,))
            return [
                {**dict(row), "payload": json.loads(row["payload"]), "receipt": json.loads(row["receipt"])}
                for row in rows
            ]
