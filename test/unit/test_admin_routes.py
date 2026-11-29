"""Tests for the Admin page's JSON routes (fake database)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from src.agent_platform.api.admin_routes import StepProgress, _step_eta
from src.agent_platform.api.app import create_app
from test.unit.conftest import FakeGroceryDatabase
from test.unit.test_chat_routes import make_config

NOW = datetime.now(UTC)
HEALTH = ("17.2", NOW - timedelta(hours=5), 2_500_000_000, 4, 100, 1, Decimal("99.1"), Decimal("0.4"))
TABLES = [("price_history", 2_700_000, 900_000_000, 2_700_000, 12, NOW)]
RUN = (7, NOW - timedelta(minutes=20), None, "running", "full", 7, None)
STEPS = [
    (1, 1, "shufersal", "stores", NOW - timedelta(minutes=20), NOW - timedelta(minutes=19),
     NOW - timedelta(minutes=19), "succeeded", 1, 1, 400, None, 1, 0, Decimal(5)),
    (2, 2, "shufersal", "prices_full", NOW - timedelta(minutes=19), NOW - timedelta(minutes=10),
     None, "loading", 417, 42, 650_000, None, 10, 1, Decimal(30)),
]
BATCHES = [
    ("shufersal", "prices_full", 10, NOW - timedelta(minutes=1), NOW, "succeeded",
     10, 64_000, 30_000, 650_000, None, "PriceFull-091.gz", "PriceFull-100.gz"),
]
CHAIN_DATA = (7290027600007, "Shufersal", 410, 402, 18_500, 2_326_435, 1_200, 300, 2_327_635,
              date(2026, 11, 28), date(2026, 11, 29))
PREVIOUS = [("shufersal", "stores", Decimal(60)), ("victory", "prices_full", Decimal(600))]


@pytest.fixture
def client():
    database = FakeGroceryDatabase(rows={
        "pg_postmaster_start_time": [HEALTH],
        "n_tup_ins": TABLES,
        "FROM grocery.etl_runs AS r": [(7, RUN[1], None, "running", "full", 7, None, 1, 650_400)],
        "COALESCE(%s, (SELECT MAX(run_id)": [RUN],
        "seconds_per_batch": STEPS,
        "JOIN grocery.etl_steps AS s ON s.step_id = b.step_id": BATCHES,
        "DISTINCT ON (s.chain, s.extract_type)": PREVIOUS,
        "in_three_or_more_chains": [(61_388, 14_366, 6_012, 12)],
        "GROUP BY ph.chain_id": [CHAIN_DATA],
    })
    app = create_app(config=make_config(), model=TestModel())
    with (
        patch("src.agent_platform.api.app.AsyncGroceryDatabase", return_value=database),
        TestClient(app) as test_client,
    ):
        test_client.database = database
        yield test_client


def test_database_health_reports_size_connections_and_tables(client) -> None:
    body = client.get("/api/admin/database").json()

    assert body["size_bytes"] == 2_500_000_000
    assert (body["connections"], body["max_connections"]) == (4, 100)
    assert body["cache_hit_percent"] == 99.1
    assert body["tables"][0] == {
        "name": "price_history", "rows": 2_700_000, "size_bytes": 900_000_000,
        "inserted": 2_700_000, "updated": 12, "last_analyzed": body["tables"][0]["last_analyzed"],
    }


def test_data_breakdown_explains_the_price_rows_per_chain(client) -> None:
    body = client.get("/api/admin/data").json()

    assert (body["products"], body["comparable_products"], body["in_three_or_more_chains"]) == (61_388, 14_366, 6_012)
    assert body["stores_without_location"] == 12
    shufersal = body["chains"][0]
    assert shufersal["chain"] == "Shufersal"
    assert (shufersal["stores_with_prices"], shufersal["current_prices"]) == (402, 2_326_435)
    assert shufersal["price_changes"] == 1_200
    assert shufersal["latest_file"] == "2026-11-29"


def test_recent_runs(client) -> None:
    body = client.get("/api/admin/runs", params={"limit": 5}).json()

    assert body[0]["run_id"] == 7 and body[0]["rows_loaded"] == 650_400
    assert client.database.params_for("FROM grocery.etl_runs AS r") == (5,)


def test_latest_run_shows_progress_eta_and_curve_points(client) -> None:
    body = client.get("/api/admin/runs/latest").json()

    loading = body["steps"][1]
    assert (loading["batches_done"], loading["batches_total"], loading["batches_failed"]) == (10, 42, 1)
    assert loading["eta_seconds"] == 32 * 30.0
    # current step 960 s + 5 steps not started x average of past steps (330 s)
    assert body["eta_seconds"] == pytest.approx(960 + 5 * 330)
    assert body["batches"][0]["prices_total"] == 650_000
    assert client.database.params_for("COALESCE(%s, (SELECT MAX(run_id)") == (None,)


def test_a_specific_run_is_looked_up_by_id(client) -> None:
    client.get("/api/admin/runs/3")

    assert client.database.params_for("COALESCE(%s, (SELECT MAX(run_id)") == (3,)


def test_no_run_yet_returns_null() -> None:
    database = FakeGroceryDatabase(rows={})
    app = create_app(config=make_config(), model=TestModel())
    with (
        patch("src.agent_platform.api.app.AsyncGroceryDatabase", return_value=database),
        TestClient(app) as test_client,
    ):
        assert test_client.get("/api/admin/runs/latest").json() is None


def test_step_eta_only_while_loading() -> None:
    base = {
        "position": 1, "chain": "victory", "extract_type": "prices_full", "started_at": NOW,
        "extracted_at": None, "finished_at": None, "files": 10, "batches_total": 4,
        "batches_done": 1, "batches_failed": 0, "rows_loaded": 0, "seconds_per_batch": 20.0,
        "eta_seconds": None, "error": None,
    }

    assert _step_eta(StepProgress(status="loading", **base)) == 60.0
    assert _step_eta(StepProgress(status="extracting", **base)) is None
