"""Deterministic synthetic checkout incident used by the UI and tests."""

from datetime import datetime, timedelta, timezone
import json

START = datetime(2026, 1, 15, 9, 0, tzinfo=timezone.utc)
SERIES = {
    "checkout-api": (2, 2, 1, 3, 2, 2, 3, 2, 1, 2, 3, 2, 3, 2, 18, 29, 17, 4, 3, 2, 2, 3, 2, 1),
    "payments-api": (1, 2, 2, 1, 1, 2, 1, 2, 1, 2, 2, 1, 1, 2, 3, 3, 2, 2, 2, 1, 2, 2, 1, 1),
    "catalog-api": (0, 1, 0, 2, 1, 1, 1, 0, 1, 2, 1, 1, 1, 0, 2, 2, 1, 1, 2, 1, 1, 1, 0, 1),
}
VOLUME = {"checkout-api": 64, "payments-api": 48, "catalog-api": 38}


def demo_logs() -> bytes:
    lines = []
    for service, series in SERIES.items():
        for bucket, errors in enumerate(series):
            for event in range(VOLUME[service]):
                stamp = START + timedelta(minutes=5 * bucket, seconds=event * 4)
                lines.append(json.dumps({
                    "timestamp": stamp.isoformat(),
                    "service": service,
                    "level": "ERROR" if event < errors else "INFO",
                }, separators=(",", ":")))
    return ("\n".join(lines) + "\n").encode()
