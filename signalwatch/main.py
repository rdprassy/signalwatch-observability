"""HTTP API and static dashboard for SignalWatch."""

from contextlib import asynccontextmanager
import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .demo import demo_logs
from .detector import LogFormatError, MAX_BODY
from .storage import Store

WEB = Path(__file__).with_name("web")


class Run(BaseModel):
    id: str
    source: str
    kind: Literal["demo", "import"]
    model: str
    created_at: str
    started_at: str
    ended_at: str
    events: int
    errors: int
    services: int
    spikes: int


class RunResult(BaseModel):
    run: Run
    reused: bool


class Window(BaseModel):
    service: str
    start: str
    events: int
    errors: int
    rate: float
    baseline: float | None
    threshold: float | None
    history: int
    status: Literal["spike", "normal", "warming_up", "low_volume"]


class Analysis(BaseModel):
    run: Run
    windows: list[Window]


class WebhookPayload(BaseModel):
    id: str
    type: Literal["error_rate.spike"]
    run_id: str
    occurred_at: str
    data: Window


class WebhookReceipt(BaseModel):
    accepted: bool
    event_id: str
    transport: Literal["simulation"]


class Delivery(BaseModel):
    id: str
    service: str
    window_start: str
    delivered_at: str
    destination: str
    status_code: int
    payload: WebhookPayload
    receipt: WebhookReceipt


def create_app(path: Path | None = None) -> FastAPI:
    store = Store(path or Path(os.environ.get("SIGNALWATCH_DB", "data/signalwatch.sqlite3")))

    @asynccontextmanager
    async def lifespan(_app):
        await run_in_threadpool(store.initialize)
        yield

    api = FastAPI(
        title="SignalWatch API",
        description="Analyze JSON Lines application logs and inspect simulated webhook deliveries.",
        version="1.0.0",
        lifespan=lifespan,
    )

    @api.get("/api/health", tags=["System"])
    def health() -> dict[str, str]:
        with store.connect() as db:
            db.execute("SELECT 1 FROM runs LIMIT 1").fetchone()
        return {"status": "ok", "database": "sqlite", "webhook": "simulated"}

    @api.get("/api/runs", tags=["Runs"])
    def runs(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[Run]:
        return store.runs(limit)

    @api.post("/api/runs/demo", status_code=201, responses={200: {"model": RunResult}}, tags=["Runs"])
    def run_demo(response: Response) -> RunResult:
        run, created = store.save(demo_logs(), "Checkout incident demo", "demo")
        response.status_code = 201 if created else 200
        return RunResult(run=Run(**run), reused=not created)

    @api.post(
        "/api/runs/import", status_code=201, tags=["Runs"],
        responses={200: {"model": RunResult}, 413: {"description": "File exceeds 2 MiB"},
                   422: {"description": "Invalid JSON Lines"}},
        openapi_extra={"requestBody": {"required": True, "content": {
            "application/x-ndjson": {"schema": {"type": "string", "format": "binary"}},
        }}},
    )
    async def import_logs(
        request: Request,
        response: Response,
        source: Annotated[str, Query(min_length=1, max_length=100)] = "application.jsonl",
    ) -> RunResult:
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_BODY:
                raise HTTPException(413, "The log file exceeds 2 MiB.")
            raw.extend(chunk)
        try:
            run, created = await run_in_threadpool(store.save, bytes(raw), source, "import")
        except LogFormatError as exc:
            raise HTTPException(422, str(exc)) from exc
        response.status_code = 201 if created else 200
        return RunResult(run=Run(**run), reused=not created)

    @api.get("/api/runs/{run_id}", tags=["Runs"], responses={404: {"description": "Run does not exist"}})
    def get_run(run_id: str) -> Analysis:
        result = store.get(run_id)
        if result is None:
            raise HTTPException(404, "Analysis run not found.")
        return result

    @api.get(
        "/api/runs/{run_id}/deliveries", tags=["Deliveries"],
        responses={404: {"description": "Run does not exist"}},
    )
    def deliveries(run_id: str) -> list[Delivery]:
        result = store.deliveries(run_id)
        if result is None:
            raise HTTPException(404, "Analysis run not found.")
        return result

    api.mount("/", StaticFiles(directory=WEB, html=True), name="dashboard")
    return api


app = create_app()
