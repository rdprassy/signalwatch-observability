from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from signalwatch.demo import demo_logs
from signalwatch.detector import Bucket, LogFormatError, MAX_BODY, parse_logs, score
from signalwatch.main import create_app
from signalwatch.storage import Store

TS = datetime(2026, 1, 15, 9, 0, tzinfo=timezone.utc)


def make_buckets(counts, service="orders", events=100):
    return [
        Bucket(service, (TS + timedelta(minutes=5 * index)).isoformat(), events, errors)
        for index, errors in enumerate(counts)
    ]


class DetectorTests(unittest.TestCase):
    def test_checkout_demo_flags_only_three_windows(self):
        windows = score(parse_logs(demo_logs()))
        spikes = [window for window in windows if window.status == "spike"]
        self.assertEqual(sum(window.events for window in windows), 3600)
        self.assertEqual(len(windows), 72)
        self.assertEqual([window.errors for window in spikes], [18, 29, 17])
        self.assertEqual({window.service for window in spikes}, {"checkout-api"})
        self.assertTrue(all(window.threshold == 0.11125 for window in spikes))

    def test_utc_and_fatal_levels(self):
        raw = (
            b'{"timestamp":"2026-01-15T14:33:59+05:30","service":"a","level":"fatal"}\n'
            b'{"timestamp":"2026-01-15T09:04:00Z","service":"a","level":"INFO"}\n'
        )
        self.assertEqual(parse_logs(raw), [Bucket("a", "2026-01-15T09:00:00Z", 2, 1)])

    def test_invalid_second_line_rejects_batch(self):
        good = demo_logs().splitlines()[0]
        with self.assertRaisesRegex(LogFormatError, "Line 2"):
            parse_logs(good + b"\n" + b'{"timestamp":"2026-01-15T09:00:00","level":"INFO","service":"a"}')

    def test_warmup_low_volume_and_strict_threshold(self):
        buckets = make_buckets([2, 2, 2, 2, 2, 10, 11, 0, 2])
        buckets[7] = replace(buckets[7], events=10, errors=9)
        windows = score(buckets)
        self.assertEqual([window.status for window in windows],
                         ["warming_up"] * 5 + ["normal", "spike", "low_volume", "normal"])
        self.assertEqual(windows[-1].history, 6)
        self.assertEqual(windows[-1].baseline, 0.02)

    def test_services_learn_separately(self):
        buckets = make_buckets([2] * 5 + [40], "a") + make_buckets([38] * 5 + [40], "b")
        flagged = [window.service for window in score(buckets) if window.status == "spike"]
        self.assertEqual(flagged, ["a"])

    def test_error_count_guard(self):
        buckets = make_buckets([0] * 5 + [4], events=20)
        self.assertEqual(score(buckets)[-1].status, "normal")

    def test_mad_raises_threshold_when_history_varies(self):
        buckets = make_buckets([0, 5, 10, 15, 20, 25, 65])
        windows = score(buckets)
        self.assertEqual(windows[-2].status, "normal")
        self.assertGreater(windows[-2].threshold, 0.30)
        self.assertEqual(windows[-1].status, "spike")


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "test.db")
        self.store.initialize()

    def test_concurrent_retry_creates_one_run(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            saved = list(pool.map(lambda _: self.store.save(demo_logs(), "demo", "demo"), range(4)))
        self.assertEqual(sum(created for _, created in saved), 1)
        self.assertEqual(len({run["id"] for run, _ in saved}), 1)
        run = saved[0][0]
        self.assertEqual(len(self.store.runs(20)), 1)
        records = self.store.deliveries(run["id"])
        self.assertEqual([record["status_code"] for record in records], [202] * 3)
        self.assertTrue(all(record["receipt"]["event_id"] == record["id"] for record in records))

    def test_simulation_failure_rolls_back_analysis(self):
        with patch("signalwatch.storage.receive_webhook", side_effect=RuntimeError("simulator failure")):
            with self.assertRaises(RuntimeError):
                self.store.save(demo_logs(), "demo", "demo")
        self.assertEqual(self.store.runs(20), [])
        _, created = self.store.save(demo_logs(), "demo", "demo")
        self.assertTrue(created)


class ApiTests(unittest.IsolatedAsyncioTestCase):
    @asynccontextmanager
    async def running_app(self):
        with tempfile.TemporaryDirectory() as folder:
            app = create_app(Path(folder) / "api.db")
            async with app.router.lifespan_context(app):
                yield app

    async def request(self, app, method, path, body=b""):
        captured = []
        sent = False
        route, _, query = path.partition("?")

        async def receive():
            nonlocal sent
            if sent:
                await asyncio.Event().wait()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            captured.append(message)

        await app({
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"}, "method": method,
            "path": route, "query_string": query.encode(), "headers": [],
            "scheme": "http", "client": ("127.0.0.1", 12345),
        }, receive, send)
        content = b"".join(message.get("body", b"") for message in captured)
        return captured[0]["status"], json.loads(content)

    async def test_api_happy_path_and_replay(self):
        async with self.running_app() as app:
            self.assertEqual((await self.request(app, "GET", "/api/health"))[1]["status"], "ok")
            status, created = await self.request(app, "POST", "/api/runs/demo")
            self.assertEqual(status, 201)
            run = created["run"]
            status, replay = await self.request(app, "POST", "/api/runs/demo")
            self.assertEqual((status, replay["reused"], replay["run"]["id"]), (200, True, run["id"]))
            status, analysis = await self.request(app, "GET", f"/api/runs/{run['id']}")
            self.assertEqual((status, len(analysis["windows"])), (200, 72))
            status, receipts = await self.request(app, "GET", f"/api/runs/{run['id']}/deliveries")
            self.assertEqual((status, len(receipts)), (200, 3))
            self.assertEqual(receipts[1]["payload"]["data"]["errors"], 29)

    async def test_import_validation_and_missing_run(self):
        async with self.running_app() as app:
            path = "/api/runs/import?source=app.jsonl"
            self.assertEqual((await self.request(app, "POST", path, b"invalid"))[0], 422)
            self.assertEqual((await self.request(app, "POST", path, b"x" * (MAX_BODY + 1)))[0], 413)
            self.assertEqual((await self.request(app, "GET", "/api/runs"))[1], [])
            self.assertEqual((await self.request(app, "GET", "/api/runs/unknown/deliveries"))[0], 404)
            status, result = await self.request(app, "POST", path, demo_logs())
            self.assertEqual((status, result["run"]["spikes"]), (201, 3))
