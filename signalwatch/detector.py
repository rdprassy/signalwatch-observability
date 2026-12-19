"""Validate JSON Lines and score five-minute service windows."""

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
from statistics import median

BUCKET_MINUTES = 5
MIN_EVENTS = 20
MIN_ERRORS = 5
MIN_HISTORY = 5
LOOKBACK = 12
MAX_BODY = 2 * 1024 * 1024
MAX_EVENTS = 25_000
MAX_SERVICES = 25
MIN_MARGIN = 0.08
MAD_MULTIPLIER = 4 * 1.4826
LEVELS = {"TRACE", "DEBUG", "INFO", "WARN", "WARNING", "ERROR", "CRITICAL", "FATAL"}
ERROR_LEVELS = {"ERROR", "CRITICAL", "FATAL"}
SERVICE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}")
TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})"
)
MODEL_VERSION = "mad-v1"


class LogFormatError(ValueError):
    """An input error suitable for displaying to the uploader."""


@dataclass(frozen=True, order=True)
class Bucket:
    service: str
    start: str
    events: int
    errors: int


@dataclass(frozen=True)
class Window:
    service: str
    start: str
    events: int
    errors: int
    rate: float
    baseline: float | None
    threshold: float | None
    history: int
    status: str


def parse_logs(raw: bytes) -> list[Bucket]:
    try:
        lines = raw.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError as exc:
        raise LogFormatError("Use a UTF-8 JSON Lines file.") from exc

    counts = defaultdict(int)
    errors = defaultdict(int)
    services = set()
    total = 0
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        total += 1
        if total > MAX_EVENTS:
            raise LogFormatError(f"Import supports up to {MAX_EVENTS:,} log events.")
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError) as exc:
            raise LogFormatError(f"Line {number} must contain one JSON object.") from exc
        if not isinstance(entry, dict):
            raise LogFormatError(f"Line {number} must contain one JSON object.")
        service, timestamp, level = (entry.get(key) for key in ("service", "timestamp", "level"))
        if not isinstance(service, str) or not SERVICE.fullmatch(service):
            raise LogFormatError(f"Line {number} needs a service name of 1–48 letters, numbers, dots, underscores or hyphens.")
        if not isinstance(level, str) or level.upper() not in LEVELS:
            raise LogFormatError(f"Line {number} needs a standard log level such as INFO or ERROR.")
        if not isinstance(timestamp, str) or not TIMESTAMP.fullmatch(timestamp):
            raise LogFormatError(f"Line {number} needs an ISO 8601 timestamp with a timezone.")
        try:
            utc = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(timezone.utc)
        except (ValueError, OverflowError) as exc:
            raise LogFormatError(f"Line {number} has an invalid timestamp.") from exc
        bucket = utc.replace(minute=utc.minute // BUCKET_MINUTES * BUCKET_MINUTES, second=0, microsecond=0)
        key = (service, bucket.isoformat(timespec="seconds").replace("+00:00", "Z"))
        services.add(service)
        if len(services) > MAX_SERVICES:
            raise LogFormatError(f"Import supports up to {MAX_SERVICES} services.")
        counts[key] += 1
        errors[key] += level.upper() in ERROR_LEVELS

    if not total:
        raise LogFormatError("Add at least one log event.")
    return sorted(Bucket(*key, events, errors[key]) for key, events in counts.items())


def score(buckets: list[Bucket]) -> list[Window]:
    histories = defaultdict(lambda: deque(maxlen=LOOKBACK))
    result = []
    for bucket in sorted(buckets):
        history = histories[bucket.service]
        rate = bucket.errors / bucket.events
        baseline = threshold = None
        if bucket.events < MIN_EVENTS:
            status = "low_volume"
        elif len(history) < MIN_HISTORY:
            status = "warming_up"
        else:
            baseline = median(history)
            mad = median(abs(value - baseline) for value in history)
            threshold = min(1.0, baseline + max(MIN_MARGIN, MAD_MULTIPLIER * mad))
            status = "spike" if bucket.errors >= MIN_ERRORS and rate > threshold else "normal"

        result.append(Window(
            bucket.service, bucket.start, bucket.events, bucket.errors, rate,
            baseline, threshold, len(history), status,
        ))
        if status in {"normal", "warming_up"}:
            history.append(rate)

    return sorted(result, key=lambda window: (window.start, window.service))
