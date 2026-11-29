"""Admin page monitoring: the schema and its links, data checks, the PC, the refresh button.

- `/api/admin/schema`: every table's columns, keys and links, with the share of
  NULLs from PostgreSQL's statistics (instant).
- `/api/admin/quality`: content checks (cut names, missing categories, keys
  that point nowhere, prices that can't be right). Some scan the price history,
  so the result is kept for a while and recomputed on demand.
- `/api/admin/host`: what the PC last reported (scheduled tasks, last log
  lines) and the latest refresh requests.
- `/api/admin/refresh`: GET says whether a refresh would find anything new;
  POST queues one. The PC runs it within a minute (run-requests.ps1).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

import pydantic
from fastapi import APIRouter, Query, Request

from src.agent_platform.errors import DatabaseUnavailableError
from src.agent_platform.grocery.monitoring_queries import (
    CHAIN_COVERAGE_SQL,
    COLUMNS_SQL,
    CONSTRAINTS_SQL,
    FRESHNESS_SQL,
    HOST_STATUS_SQL,
    LATEST_REQUESTS_SQL,
    LATEST_RUN_SQL,
    NAME_MATCHES_SQL,
    NAME_SOURCES_SQL,
    ORPHANS_SQL_TEMPLATE,
    PRICE_CHECKS_SQL,
    PRODUCT_CHECKS_SQL,
    REFERENCED_SQL_TEMPLATE,
    REQUEST_REFRESH_SQL,
    SCHEMA_NAME,
)
from src.database_loader.product_names import CHAIN_NAME_LENGTH_CAPS

SCHEMA_PATH = "/api/admin/schema"
QUALITY_PATH = "/api/admin/quality"
HOST_PATH = "/api/admin/host"
REFRESH_PATH = "/api/admin/refresh"

HOST_NAME = "pc"
QUALITY_MAX_AGE_SECONDS = 15 * 60
CHECK_TIMEOUT_MS = 120_000          # one check; the session default (15 s) is for the chat tools
FRESHNESS_TIMEOUT_MS = 60_000
SPARSE_NULL_PERCENT = 50.0
RECENT_REQUESTS = 5
RUNNING = "running"
STALE_RUN_HOURS = 6


# ---------------------------------------------------------------- schema
class ColumnInfo(pydantic.BaseModel):
    name: str
    type: str
    not_null: bool
    null_percent: float | None       # None: no statistics yet (empty table, view)
    distinct: int | None
    keys: list[str]                  # "PK", "FK", "UQ", "link"


class LinkInfo(pydantic.BaseModel):
    """`table.columns` points at `references_table.references_columns`."""

    table: str
    columns: list[str]
    references_table: str
    references_columns: list[str]
    declared: bool                   # a FOREIGN KEY the database enforces, or a link by name only


class TableInfo(pydantic.BaseModel):
    name: str
    kind: str
    estimated_rows: int
    size_bytes: int
    primary_key: list[str]
    columns: list[ColumnInfo]


class SchemaInfo(pydantic.BaseModel):
    schema_name: str
    tables: list[TableInfo]
    links: list[LinkInfo]


def _distinct(n_distinct: float | None, rows: int) -> int | None:
    # PostgreSQL stores a negative n_distinct as a share of the rows.
    if n_distinct is None:
        return None
    return round(-n_distinct * rows) if n_distinct < 0 else round(n_distinct)


def infer_links(
    tables: dict[str, list[str]],
    primary_keys: dict[str, list[str]],
    foreign_keys: Iterable[LinkInfo],
) -> list[LinkInfo]:
    """Declared foreign keys, plus the links the schema makes only by column name.

    Most tables here join on shared key columns (chain_id, store_id,
    item_code) without a FOREIGN KEY. A table is linked to the table that owns
    a key when it has all the key's columns. The owner of a key is the table
    declared foreign keys point at; if none do, the only table whose primary
    key is exactly those columns. A key owned by several tables with no
    declared target (e.g. item_code in price_comparison and
    product_classification) is left out rather than guessed.
    """

    declared = list(foreign_keys)
    owners: dict[tuple[str, ...], str] = {}
    for link in declared:
        owners.setdefault(tuple(link.references_columns), link.references_table)
    by_key: dict[tuple[str, ...], list[str]] = {}
    for table, key in primary_keys.items():
        by_key.setdefault(tuple(key), []).append(table)
    for key, owning in by_key.items():
        if key not in owners and len(owning) == 1:
            owners[key] = owning[0]

    seen = {(link.table, link.references_table) for link in declared}
    implicit = []
    for key, owner in sorted(owners.items()):
        for table, columns in sorted(tables.items()):
            if table == owner or (table, owner) in seen or not set(key) <= set(columns):
                continue
            seen.add((table, owner))
            implicit.append(LinkInfo(
                table=table, columns=list(key), references_table=owner,
                references_columns=list(key), declared=False,
            ))
    return declared + implicit


async def load_schema(database: Any) -> SchemaInfo:
    columns = await database.fetch_all(COLUMNS_SQL, (SCHEMA_NAME,))
    constraints = await database.fetch_all(CONSTRAINTS_SQL, (SCHEMA_NAME,))

    primary_keys: dict[str, list[str]] = {}
    unique: dict[str, set[str]] = {}
    foreign_keys = []
    for table, kind, _name, cols, ref_table, ref_cols in constraints:
        if kind == "p":
            primary_keys[table] = list(cols)
        elif kind == "u":
            unique.setdefault(table, set()).update(cols)
        elif kind == "f":
            foreign_keys.append(LinkInfo(
                table=table, columns=list(cols), references_table=ref_table,
                references_columns=list(ref_cols), declared=True,
            ))

    tables: dict[str, TableInfo] = {}
    for table, kind, rows, size, column, col_type, not_null, null_frac, n_distinct in columns:
        info = tables.setdefault(table, TableInfo(
            name=table, kind=kind, estimated_rows=rows, size_bytes=size,
            primary_key=primary_keys.get(table, []), columns=[],
        ))
        info.columns.append(ColumnInfo(
            name=column, type=col_type, not_null=not_null,
            null_percent=None if null_frac is None else round(float(null_frac) * 100, 1),
            distinct=_distinct(None if n_distinct is None else float(n_distinct), rows),
            keys=[],
        ))

    links = infer_links(
        {name: [c.name for c in info.columns] for name, info in tables.items()},
        {name: key for name, key in primary_keys.items() if name in tables},
        foreign_keys,
    )
    for info in tables.values():
        fk_columns = {c for link in links if link.table == info.name and link.declared for c in link.columns}
        link_columns = {c for link in links if link.table == info.name and not link.declared for c in link.columns}
        for column in info.columns:
            column.keys = [
                label for label, present in (
                    ("PK", column.name in info.primary_key),
                    ("FK", column.name in fk_columns),
                    ("link", column.name in link_columns and column.name not in fk_columns),
                    ("UQ", column.name in unique.get(info.name, set())),
                ) if present
            ]
    return SchemaInfo(schema_name=SCHEMA_NAME, tables=list(tables.values()), links=links)


# ---------------------------------------------------------------- data checks
class NameSource(pydantic.BaseModel):
    chain_id: int | None
    chain: str
    cap: int | None
    products: int
    cut: int


class CountByLabel(pydantic.BaseModel):
    label: str
    count: int


class OrphanCheck(pydantic.BaseModel):
    table: str
    columns: list[str]
    references_table: str
    rows: int | None                 # None: the check timed out or failed
    error: str | None = None


class LinkStats(pydantic.BaseModel):
    """How well a link joins: shown when hovering it in the schema graph.

    `unmatched`: rows of `table` whose key finds nothing in `references_table`
    (always 0 for an enforced foreign key). `referenced`: rows of
    `references_table` that at least one row of `table` points at.
    """

    table: str
    columns: list[str]
    references_table: str
    declared: bool
    unmatched: int | None            # None: the check timed out or failed
    referenced: int | None
    error: str | None = None


class SparseColumn(pydantic.BaseModel):
    table: str
    column: str
    null_percent: float


class QualityReport(pydantic.BaseModel):
    checked_at: datetime
    took_seconds: float
    products: int
    without_name: int
    cut_names: int
    comparable: int
    comparable_cut_names: int
    comparable_without_category: int
    with_english_name: int
    name_sources: list[NameSource]
    name_matches: list[CountByLabel]
    current_prices_without_price: int
    zero_or_negative_prices: int
    prices_above_5000: int
    stores_without_prices: int
    chain_coverage: list[CountByLabel]       # label = number of chains
    orphans: list[OrphanCheck]               # the links not enforced, for the table of keys that point nowhere
    links: list[LinkStats]                   # every link between two tables, for the schema graph
    sparse_columns: list[SparseColumn]


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def orphan_sql(link: LinkInfo) -> str:
    """Rows of the link's table whose key has no match in the table it points at."""

    return ORPHANS_SQL_TEMPLATE.format(
        schema=_quote(SCHEMA_NAME), table=_quote(link.table), target=_quote(link.references_table),
        not_null=" AND ".join(f"t.{_quote(c)} IS NOT NULL" for c in link.columns),
        join=" AND ".join(
            f"r.{_quote(rc)} = t.{_quote(c)}" for c, rc in zip(link.columns, link.references_columns, strict=True)
        ),
    )


def referenced_sql(link: LinkInfo) -> str:
    """Rows of the table a link points at that at least one row of the link's table refers to."""

    return REFERENCED_SQL_TEMPLATE.format(
        schema=_quote(SCHEMA_NAME), table=_quote(link.table), target=_quote(link.references_table),
        join=" AND ".join(
            f"t.{_quote(c)} = r.{_quote(rc)}" for c, rc in zip(link.columns, link.references_columns, strict=True)
        ),
    )


async def _count(database: Any, sql: str, slow: dict[str, Any]) -> tuple[int | None, str | None]:
    try:
        row = await database.fetch_one(sql, (), **slow)
    except DatabaseUnavailableError as error:   # one slow check must not hide the others
        return None, type(error).__name__
    return (int(row[0]) if row else 0), None


def _caps() -> tuple[list[int], list[int]]:
    chain_ids = list(CHAIN_NAME_LENGTH_CAPS)
    return [int(chain_id) for chain_id in chain_ids], [CHAIN_NAME_LENGTH_CAPS[c] for c in chain_ids]


async def run_quality_checks(database: Any) -> QualityReport:
    started = time.monotonic()
    caps = _caps()
    slow = {"statement_timeout_ms": CHECK_TIMEOUT_MS}
    product = await database.fetch_one(PRODUCT_CHECKS_SQL, caps, **slow)
    sources = await database.fetch_all(NAME_SOURCES_SQL, caps, **slow)
    matches = await database.fetch_all(NAME_MATCHES_SQL, (), **slow)
    prices = await database.fetch_one(PRICE_CHECKS_SQL, (), **slow)
    coverage = await database.fetch_all(CHAIN_COVERAGE_SQL, (), **slow)

    schema = await load_schema(database)
    kinds = {table.name: table for table in schema.tables}
    links = []
    for link in schema.links:
        source, target = kinds.get(link.table), kinds.get(link.references_table)
        if source is None or target is None or source.kind != "table" or target.kind != "table":
            continue                 # views are drawn in the list, not checked
        if source.estimated_rows == 0:
            continue                 # an empty table joins nothing
        unmatched, error = (0, None) if link.declared else await _count(database, orphan_sql(link), slow)
        referenced, referenced_error = await _count(database, referenced_sql(link), slow)
        links.append(LinkStats(
            table=link.table, columns=link.columns, references_table=link.references_table,
            declared=link.declared, unmatched=unmatched, referenced=referenced, error=error or referenced_error,
        ))
    orphans = [
        OrphanCheck(table=s.table, columns=s.columns, references_table=s.references_table, rows=s.unmatched,
                    error=s.error if s.unmatched is None else None)
        for s in links if not s.declared
    ]

    sparse = [
        SparseColumn(table=table.name, column=column.name, null_percent=column.null_percent)
        for table in schema.tables if table.kind == "table"
        for column in table.columns
        if column.null_percent is not None and column.null_percent >= SPARSE_NULL_PERCENT
    ]
    return QualityReport(
        checked_at=datetime.now().astimezone(),
        took_seconds=round(time.monotonic() - started, 1),
        products=product[0], without_name=product[1], cut_names=product[2], comparable=product[3],
        comparable_cut_names=product[4], comparable_without_category=product[5], with_english_name=product[6],
        name_sources=[
            NameSource(chain_id=row[0], chain=row[1], cap=row[2], products=row[3], cut=row[4]) for row in sources
        ],
        name_matches=[CountByLabel(label=row[0], count=row[1]) for row in matches],
        current_prices_without_price=prices[0], zero_or_negative_prices=prices[1],
        prices_above_5000=prices[2], stores_without_prices=prices[3],
        chain_coverage=[CountByLabel(label=str(row[0]), count=row[1]) for row in coverage],
        orphans=orphans,
        links=links,
        sparse_columns=sorted(sparse, key=lambda s: -s.null_percent),
    )


# ---------------------------------------------------------------- the PC and refresh requests
class RefreshRequest(pydantic.BaseModel):
    request_id: int
    requested_at: datetime
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    exit_code: int | None
    note: str | None


class HostStatus(pydantic.BaseModel):
    reported_at: datetime | None     # None: the PC never reported (update.ps1 not updated yet)
    payload: dict[str, Any] | None
    requests: list[RefreshRequest]


class ChainFreshness(pydantic.BaseModel):
    chain_id: int
    chain: str
    latest_file: date | None
    up_to_date: bool


class RefreshCheck(pydantic.BaseModel):
    """What a refresh would do now, shown before asking to start one."""

    can_start: bool
    verdict: str
    israel_today: date | None
    chains: list[ChainFreshness]
    running_run_id: int | None
    open_request: RefreshRequest | None


class RefreshOutcome(pydantic.BaseModel):
    outcome: str                     # queued | waiting | running
    message: str
    request_id: int | None
    run_id: int | None


OUTCOME_MESSAGES = {
    "queued": "Refresh #{request_id} is queued. The PC starts it within a minute; follow it here.",
    "waiting": "Refresh request #{request_id} is already waiting or running: nothing new was queued.",
    "running": "Data refresh #{run_id} is running now: wait for it to finish.",
}


def _request(row: tuple[Any, ...]) -> RefreshRequest:
    return RefreshRequest(
        request_id=row[0], requested_at=row[1], status=row[2], started_at=row[3],
        finished_at=row[4], exit_code=row[5], note=row[6],
    )


def refresh_verdict(
    chains: list[ChainFreshness], running_run_id: int | None, open_request: RefreshRequest | None
) -> tuple[bool, str]:
    if running_run_id is not None:
        return False, f"Data refresh #{running_run_id} is running now."
    if open_request is not None:
        return False, f"Refresh request #{open_request.request_id} is already {open_request.status}."
    stale = [c.chain for c in chains if not c.up_to_date]
    if not stale:
        return True, "Every chain already has today's files: a refresh would probably find nothing new."
    if len(stale) == len(chains):
        return True, "No chain has today's files loaded yet: a refresh should bring new prices."
    return True, f"{len(stale)} of {len(chains)} chains don't have today's files loaded yet: {', '.join(stale)}."


def build_monitoring_router() -> APIRouter:
    router = APIRouter()
    cache: dict[str, Any] = {"report": None, "at": 0.0}
    lock = asyncio.Lock()

    @router.get(SCHEMA_PATH, response_model=SchemaInfo)
    async def schema(request: Request) -> SchemaInfo:
        """Tables, columns, keys and links, with the share of NULLs per column."""

        return await load_schema(request.app.state.platform.database)

    @router.get(QUALITY_PATH, response_model=QualityReport)
    async def quality(request: Request, fresh: bool = Query(False)) -> QualityReport:
        """Content checks; kept 15 minutes unless `fresh` is set."""

        async with lock:             # two open Admin pages run the checks once
            age = time.monotonic() - cache["at"]
            if fresh or cache["report"] is None or age > QUALITY_MAX_AGE_SECONDS:
                cache["report"] = await run_quality_checks(request.app.state.platform.database)
                cache["at"] = time.monotonic()
            return cache["report"]

    @router.get(HOST_PATH, response_model=HostStatus)
    async def host(request: Request) -> HostStatus:
        """What the PC reported last: its scheduled tasks and the last line of each log."""

        database = request.app.state.platform.database
        row = await database.fetch_one(HOST_STATUS_SQL, (HOST_NAME,))
        requests = await database.fetch_all(LATEST_REQUESTS_SQL, (RECENT_REQUESTS,))
        return HostStatus(
            reported_at=row[1] if row else None,
            payload=row[0] if row else None,
            requests=[_request(r) for r in requests],
        )

    @router.get(REFRESH_PATH, response_model=RefreshCheck)
    async def refresh_check(request: Request) -> RefreshCheck:
        """Would a refresh find anything new, and can one start now?"""

        database = request.app.state.platform.database
        rows = await database.fetch_all(FRESHNESS_SQL, (), statement_timeout_ms=FRESHNESS_TIMEOUT_MS)
        today = rows[0][3] if rows else None
        chains = [
            ChainFreshness(chain_id=r[0], chain=r[1], latest_file=r[2],
                           up_to_date=r[2] is not None and today is not None and r[2] >= today)
            for r in rows
        ]
        run = await database.fetch_one(LATEST_RUN_SQL)
        running = None
        if run and run[3] == RUNNING:
            started: datetime = run[1]
            if (datetime.now(started.tzinfo) - started).total_seconds() < STALE_RUN_HOURS * 3600:
                running = run[0]
        open_request = next(
            (_request(r) for r in await database.fetch_all(LATEST_REQUESTS_SQL, (1,))
             if r[2] in ("pending", "started")),
            None,
        )
        can_start, verdict = refresh_verdict(chains, running, open_request)
        return RefreshCheck(
            can_start=can_start, verdict=verdict, israel_today=today, chains=chains,
            running_run_id=running, open_request=open_request,
        )

    @router.post(REFRESH_PATH, response_model=RefreshOutcome)
    async def request_refresh(request: Request) -> RefreshOutcome:
        """Queue a full refresh (the PC runs refresh-data.ps1 within a minute)."""

        row = await request.app.state.platform.database.fetch_one(
            REQUEST_REFRESH_SQL, (), read_write=True
        )
        outcome, request_id, run_id = row
        return RefreshOutcome(
            outcome=outcome, request_id=request_id, run_id=run_id,
            message=OUTCOME_MESSAGES[outcome].format(request_id=request_id, run_id=run_id),
        )

    return router
