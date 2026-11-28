"""Tests for the web app's JSON routes and static files (fake database, no model calls)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from src.agent_platform.api.app import create_app
from test.unit.conftest import FakeGroceryDatabase
from test.unit.test_chat_routes import make_config

OVERVIEW_ROW = (61_768, 14_816, 6_000, 0, 587)
SUMMARY_ROW = (6_000, 1_000, 3_000, 500, 1_500, 3_400, 700, 1_500)
REFRESH_ROW = (datetime(2026, 11, 28, 5, 40, tzinfo=UTC), date(2026, 11, 28))
PRODUCT_ROW = (
    7290000000001, "חלב 3%", "Milk 3%", "Tnuva",
    Decimal("6.90"), Decimal("6.50"), None, Decimal("6.50"),
)


def client_for(rows: dict) -> TestClient:
    database = FakeGroceryDatabase(rows=rows)
    app = create_app(config=make_config(), model=TestModel())
    patcher = patch("src.agent_platform.api.app.AsyncGroceryDatabase", return_value=database)
    patcher.start()
    client = TestClient(app)
    client.__enter__()
    client.database = database
    client.patcher = patcher
    return client


@pytest.fixture
def client():
    test_client = client_for({
        "products_in_all_three_chains": [OVERVIEW_ROW],
        "counted": [SUMMARY_ROW],
        "refresh_log": [REFRESH_ROW],
        "item_name_en ILIKE": [PRODUCT_ROW],
    })
    yield test_client
    test_client.__exit__(None, None, None)
    test_client.patcher.stop()


def test_overview_reports_counts_wins_and_last_refresh(client) -> None:
    body = client.get("/api/overview").json()

    assert body["products"] == 61_768
    assert body["stores"] == 587
    assert body["cheapest"] == {
        "products": 6_000, "shufersal": 1_000, "rami_levy": 3_000, "victory": 500, "tied": 1_500,
    }
    assert body["latest_extraction_date"] == "2026-11-28"
    assert client.database.params_for("counted") == (3,)


def test_overview_without_loaded_prices_has_no_winner() -> None:
    test_client = client_for({"products_in_all_three_chains": [(0, 0, 0, 0, 0)], "counted": [(0, 0, 0, 0, 0, 0, 0, 0)]})
    try:
        body = test_client.get("/api/overview").json()
    finally:
        test_client.__exit__(None, None, None)
        test_client.patcher.stop()

    assert body["cheapest"] is None
    assert body["refreshed_at"] is None


def test_product_search_returns_prices_per_chain(client) -> None:
    body = client.get("/api/products", params={"q": " milk "}).json()

    assert body == [{
        "item_code": 7290000000001, "item_name": "חלב 3%", "item_name_en": "Milk 3%",
        "manufacture_name": "Tnuva", "shufersal_price": 6.9, "rami_levy_price": 6.5,
        "victory_price": None, "best_price": 6.5,
    }]
    assert client.database.params_for("item_name_en ILIKE") == ("%milk%", "%milk%", "milk", 30)


def test_product_search_rejects_a_one_letter_query(client) -> None:
    assert client.get("/api/products", params={"q": "m"}).status_code == 422


def test_static_files_are_served(client) -> None:
    assert client.get("/js/app.js").status_code == 200
    assert client.get("/manifest.webmanifest").status_code == 200


def test_api_routes_win_over_the_static_mount(client) -> None:
    assert client.get("/health").json()["status"] == "ok"
