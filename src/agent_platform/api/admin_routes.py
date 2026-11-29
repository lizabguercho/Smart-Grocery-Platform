"""Read-only JSON routes for the Admin page: database health, table sizes, data refreshes.

Everything goes through the chat service's read-only pool, so the Admin page
can watch the database but never change it.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pydantic
from fastapi import APIRouter, Query, Request

from src.agent_platform.grocery.admin_queries import (
    DATA_BREAKDOWN_SQL,
    DATA_TOTALS_SQL,
    DATABASE_HEALTH_SQL,
    PREVIOUS_STEP_SECONDS_SQL,
    RECENT_RUNS_SQL,
    RUN_BATCHES_SQL,
    RUN_SQL,
    RUN_STEPS_SQL,
    TABLE_SIZES_SQL,
)
from src.agent_platform.grocery.records import MANY_CHAINS_THRESHOLD

DATABASE_PATH = "/api/admin/database"
DATA_PATH = "/api/admin/data"
RUNS_PATH = "/api/admin/runs"
RUN_PATH = "/api/admin/runs/{run_id}"
LATEST_RUN_PATH = "/api/admin/runs/latest"

DEFAULT_RUNS = 15
MAX_RUNS = 100
RUNNING = "running"


def _float(value: Decimal | float | None) -> float | None:
    return float(value) if value is not None else None


class TableSize(pydantic.BaseModel):
    name: str
    rows: int
    size_bytes: int
    inserted: int
    updated: int
    last_analyzed: datetime | None


class DatabaseHealth(pydantic.BaseModel):
    status: str
    version: str
    started_at: datetime
    size_bytes: int
    connections: int
    max_connections: int
    active_queries: int
    cache_hit_percent: float | None
    longest_query_seconds: float
    tables: list[TableSize]


class ChainData(pydantic.BaseModel):
    """One chain's share of the price rows (a price row = one product in one store)."""

    chain_id: int
    chain: str
    stores: int
    stores_with_prices: int
    products: int
    current_prices: int
    price_changes: int
    price_changes_7_days: int
    history_records: int
    history_since: date | None
    latest_file: date | None


class DataBreakdown(pydantic.BaseModel):
    products: int
    comparable_products: int
    in_three_or_more_chains: int
    # Not in data/reference/store_locations.csv yet, so missing from nearby search
    stores_without_location: int
    chains: list[ChainData]


class RunSummary(pydantic.BaseModel):
    run_id: int
    started_at: datetime
    finished_at: datetime | None
    status: str
    mode: str
    steps_total: int
    steps_done: int
    rows_loaded: int
    error: str | None


class StepProgress(pydantic.BaseModel):
    position: int
    chain: str
    extract_type: str
    status: str
    started_at: datetime
    extracted_at: datetime | None
    finished_at: datetime | None
    files: int | None
    batches_total: int | None
    batches_done: int
    batches_failed: int
    rows_loaded: int
    seconds_per_batch: float | None
    eta_seconds: float | None
    error: str | None


class BatchPoint(pydantic.BaseModel):
    """One batch: a point of the live curve, and a line of the batch log."""

    chain: str
    extract_type: str
    batch_index: int
    started_at: datetime
    finished_at: datetime | None
    status: str
    files: int
    rows_parsed: int | None
    products_total: int | None
    prices_total: int | None
    first_file: str | None
    last_file: str | None
    error: str | None


class RunDetail(pydantic.BaseModel):
    run_id: int
    started_at: datetime
    finished_at: datetime | None
    status: str
    mode: str
    steps_total: int
    error: str | None
    eta_seconds: float | None
    eta_basis: str
    steps: list[StepProgress]
    batches: list[BatchPoint]


def _step_eta(step: StepProgress) -> float | None:
    """Remaining batches at this step's own average speed."""

    if step.status != "loading" or not step.batches_total or step.seconds_per_batch is None:
        return None
    return max(step.batches_total - step.batches_done, 0) * step.seconds_per_batch


def build_admin_router() -> APIRouter:
    router = APIRouter()

    @router.get(DATABASE_PATH, response_model=DatabaseHealth)
    async def database_health(request: Request) -> DatabaseHealth:
        """Version, uptime, size, connections, cache hit ratio, and every table's size."""

        database = request.app.state.platform.database
        health = await database.fetch_one(DATABASE_HEALTH_SQL)
        tables = await database.fetch_all(TABLE_SIZES_SQL)
        return DatabaseHealth(
            status="ok",
            version=health[0],
            started_at=health[1],
            size_bytes=health[2],
            connections=health[3],
            max_connections=health[4],
            active_queries=health[5],
            cache_hit_percent=_float(health[6]),
            longest_query_seconds=_float(health[7]) or 0.0,
            tables=[
                TableSize(
                    name=row[0], rows=row[1], size_bytes=row[2],
                    inserted=row[3], updated=row[4], last_analyzed=row[5],
                )
                for row in tables
            ],
        )

    @router.get(DATA_PATH, response_model=DataBreakdown)
    async def data_breakdown(request: Request) -> DataBreakdown:
        """What the rows are: stores, products, current prices and price changes per chain."""

        database = request.app.state.platform.database
        totals = await database.fetch_one(DATA_TOTALS_SQL, (MANY_CHAINS_THRESHOLD,))
        chains = await database.fetch_all(DATA_BREAKDOWN_SQL)
        return DataBreakdown(
            products=totals[0], comparable_products=totals[1], in_three_or_more_chains=totals[2],
            stores_without_location=totals[3],
            chains=[
                ChainData(
                    chain_id=row[0], chain=row[1], stores=row[2], stores_with_prices=row[3],
                    products=row[4], current_prices=row[5], price_changes=row[6],
                    price_changes_7_days=row[7], history_records=row[8],
                    history_since=row[9], latest_file=row[10],
                )
                for row in chains
            ],
        )

    @router.get(RUNS_PATH, response_model=list[RunSummary])
    async def recent_runs(
        request: Request, limit: int = Query(DEFAULT_RUNS, ge=1, le=MAX_RUNS)
    ) -> list[RunSummary]:
        """The latest data refreshes, newest first."""

        rows = await request.app.state.platform.database.fetch_all(RECENT_RUNS_SQL, (limit,))
        return [
            RunSummary(
                run_id=row[0], started_at=row[1], finished_at=row[2], status=row[3],
                mode=row[4], steps_total=row[5], error=row[6], steps_done=row[7],
                rows_loaded=row[8],
            )
            for row in rows
        ]

    # Declared before RUN_PATH, so "latest" is not read as a run id.
    @router.get(LATEST_RUN_PATH, response_model=RunDetail | None)
    async def latest_run(request: Request) -> RunDetail | None:
        """The newest refresh in detail (null if none ran yet)."""

        return await _run_detail(request, None)

    @router.get(RUN_PATH, response_model=RunDetail | None)
    async def run_detail(request: Request, run_id: int) -> RunDetail | None:
        """One refresh: its steps with progress and ETA, and every batch."""

        return await _run_detail(request, run_id)

    return router


async def _run_detail(request: Request, run_id: int | None) -> RunDetail | None:
    database = request.app.state.platform.database
    run = await database.fetch_one(RUN_SQL, (run_id,))
    if run is None:
        return None
    resolved_id, mode, status = run[0], run[4], run[3]
    steps = []
    for row in await database.fetch_all(RUN_STEPS_SQL, (resolved_id,)):
        step = StepProgress(
            position=row[1], chain=row[2], extract_type=row[3],
            started_at=row[4], extracted_at=row[5], finished_at=row[6], status=row[7],
            files=row[8], batches_total=row[9], rows_loaded=row[10], error=row[11],
            batches_done=row[12], batches_failed=row[13], seconds_per_batch=_float(row[14]),
            eta_seconds=None,
        )
        step.eta_seconds = _step_eta(step)
        steps.append(step)
    batches = [
        BatchPoint(
            chain=row[0], extract_type=row[1], batch_index=row[2], started_at=row[3],
            finished_at=row[4], status=row[5], files=row[6], rows_parsed=row[7],
            products_total=row[8], prices_total=row[9], error=row[10],
            first_file=row[11], last_file=row[12],
        )
        for row in await database.fetch_all(RUN_BATCHES_SQL, (resolved_id,))
    ]
    eta, basis = None, "finished"
    if status == RUNNING:
        eta, basis = await _run_eta(request, resolved_id, mode, run[5], steps)
    return RunDetail(
        run_id=resolved_id, started_at=run[1], finished_at=run[2], status=status,
        mode=mode, steps_total=run[5], error=run[6], eta_seconds=eta, eta_basis=basis,
        steps=steps, batches=batches,
    )


async def _run_eta(
    request: Request, run_id: int, mode: str, steps_total: int, steps: list[StepProgress]
) -> tuple[float | None, str]:
    """Current step: its own batch speed. Later steps: how long they took last time."""

    previous = {
        (row[0], row[1]): float(row[2])
        for row in await request.app.state.platform.database.fetch_all(
            PREVIOUS_STEP_SECONDS_SQL, (mode, run_id)
        )
    }
    current = next((step for step in steps if step.finished_at is None), None)
    if current is None:
        return None, "no step running"
    remaining = current.eta_seconds
    if remaining is None:
        known = previous.get((current.chain, current.extract_type))
        if known is None:
            return None, "first run of this step: no history yet"
        elapsed = (datetime.now(current.started_at.tzinfo) - current.started_at).total_seconds()
        remaining = max(known - elapsed, 0.0)
    # Steps not started yet are unknown by name here, so use the average of past steps.
    steps_left = steps_total - len(steps)
    if steps_left > 0:
        if not previous:
            return None, "first run: no history yet for the next steps"
        remaining += steps_left * (sum(previous.values()) / len(previous))
    return remaining, f"current step's speed + previous {mode} run"
