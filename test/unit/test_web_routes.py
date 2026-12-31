"""Tests for the web app's JSON routes and static files (fake database, no model calls)."""

from __future__ import annotations

import re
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
# CHEAPEST_CHAIN_SUMMARY_SQL: (products, tied, chain_id, priced, outright, best_or_tied)
SUMMARY_ROWS = [
    (6_000, 1_500, 7290027600007, 5_800, 1_000, 1_900),
    (6_000, 1_500, 7290058140886, 5_500, 3_000, 3_400),
    (6_000, 1_500, 7290803800003, 2_000, 500, 900),
]
REFRESH_ROW = (datetime(2026, 11, 28, 5, 40, tzinfo=UTC), date(2026, 11, 28))
PRODUCT_ROW = (
    7290000000001, "חלב 3%", "Milk 3%", "Tnuva", Decimal("6.50"),
    [[7290027600007, 6.9], [7290058140886, 6.5], [7290103152017, 6.5]],
)
SINGLE_CHAIN_ROW = (7290000000002, "לחם", None, None, None, [])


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
        "products_in_many_chains": [OVERVIEW_ROW],
        "considered": SUMMARY_ROWS,
        "refresh_log": [REFRESH_ROW],
        "translate(p.item_name": [PRODUCT_ROW, SINGLE_CHAIN_ROW],
    })
    yield test_client
    test_client.__exit__(None, None, None)
    test_client.patcher.stop()


def test_overview_reports_counts_wins_and_last_refresh(client) -> None:
    body = client.get("/api/overview").json()

    assert body["products"] == 61_768
    assert body["stores"] == 587
    assert body["products_in_many_chains"] == 6_000
    assert body["many_chains_threshold"] == 3
    assert (body["cheapest_products"], body["cheapest_tied"]) == (6_000, 1_500)
    assert body["cheapest"][1] == {
        "slug": "rami_levy", "name": "Rami Levy", "products_priced": 5_500,
        "outright": 3_000, "best_or_tied": 3_400,
    }
    assert [chain["slug"] for chain in body["cheapest"]] == ["shufersal", "rami_levy", "yochananof"]
    assert body["latest_extraction_date"] == "2026-11-28"
    assert client.database.params_for("considered") == (2,)
    assert client.database.params_for("products_in_many_chains") == (3,)


def test_overview_without_loaded_prices_has_no_winner() -> None:
    test_client = client_for({"products_in_many_chains": [(0, 0, 0, 0, 0)], "considered": []})
    try:
        body = test_client.get("/api/overview").json()
    finally:
        test_client.__exit__(None, None, None)
        test_client.patcher.stop()

    assert body["cheapest"] == []
    assert body["cheapest_products"] == 0
    assert body["refreshed_at"] is None


def test_chains_lists_every_chain_in_display_order(client) -> None:
    body = client.get("/api/chains").json()

    assert body[0] == {"slug": "shufersal", "name": "Shufersal"}
    assert [chain["slug"] for chain in body] == [
        "shufersal", "rami_levy", "victory", "yochananof",
        "osher_ad", "tiv_taam", "keshet_teamim", "mahsanei_hashuk",
        "carrefour", "super_bareket", "hatzi_hinam",
    ]


def test_product_search_returns_prices_per_chain(client) -> None:
    body = client.get("/api/products", params={"q": " milk "}).json()

    assert body == [
        {
            "item_code": 7290000000001, "item_name": "חלב 3%", "item_name_en": "Milk 3%",
            "manufacture_name": "Tnuva", "best_price": 6.5,
            "per_kilogram": False, "same_product": None, "only_in_chains": None, "size": None, "size_order": 0,
            "fat_percent": None, "kinds": [], "image_url": None,
            "prices": [
                {"chain": "shufersal", "price": 6.9},
                {"chain": "rami_levy", "price": 6.5},
                {"chain": "osher_ad", "price": 6.5},
            ],
        },
        {
            "item_code": 7290000000002, "item_name": "לחם", "item_name_en": None,
            "manufacture_name": None, "best_price": None, "prices": [],
            "per_kilogram": False, "same_product": None, "only_in_chains": None, "size": None, "size_order": 0,
            "fat_percent": None, "kinds": [], "image_url": None,
        },
    ]
    params = client.database.params_for("translate(p.item_name")
    assert params[0] == ["%חלב%"]
    assert params[-1] == 30


def test_product_search_marks_the_same_loose_product_from_different_growers() -> None:
    def row(code: int, name: str) -> tuple:
        return (code, name, None, None, Decimal("15.90"), [[7290027600007, 15.9]])

    test_client = client_for({
        "product_chain_names": [],
        "translate(p.item_name": [
            row(1, "עגבניה מגי טעם ישראלי"), row(2, "עגבניות מגי"), row(3, "עגבניות מגי קופסא 1300 ג"),
        ],
        "p.unit_qty": [
            (1, "קילוגרם", "1 קילוגרם", True, Decimal(1), None),
            (2, "לא ידוע", "קילוגרם", True, Decimal(1), None),
            (3, "גרם", "100 גרם", False, Decimal(1300), "https://images.openfoodfacts.org/a.jpg"),
        ],
    })
    try:
        first, second, box = test_client.get("/api/products", params={"q": "עגבניה"}).json()
    finally:
        test_client.close()

    assert first["per_kilogram"] and second["per_kilogram"]
    assert first["same_product"] == second["same_product"] is not None
    assert box["per_kilogram"] is False and box["same_product"] is None
    assert first["size"] is None, "loose produce is priced per kilogram, it has no pack size"
    assert (box["size"], box["image_url"]) == ("1.3 kg", "/api/products/3/picture")


def test_product_without_a_picture_is_not_found(client) -> None:
    answer = client.get("/api/products/7290000000001/picture")
    assert answer.status_code == 404
    assert answer.headers["cache-control"] == "no-store"
    assert client.get("/api/products/0/picture").status_code == 422


def test_product_search_rejects_a_one_letter_query(client) -> None:
    assert client.get("/api/products", params={"q": "m"}).status_code == 422


def test_static_files_are_served(client) -> None:
    assert client.get("/js/app.js").status_code == 200
    assert client.get("/js/home.js").status_code == 200
    assert client.get("/js/art.js").status_code == 200
    assert client.get("/js/chains.js").status_code == 200
    assert client.get("/manifest.webmanifest").status_code == 200


@pytest.mark.parametrize("path", ["/", "/js/app.js", "/css/styles.css", "/manifest.webmanifest"])
def test_browsers_check_for_a_newer_file_after_an_update(client, path: str) -> None:
    first = client.get(path)
    assert first.headers["cache-control"] == "no-cache"

    again = client.get(path, headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    assert again.headers["cache-control"] == "no-cache"


def test_every_chain_has_a_logo_file(client) -> None:
    chains_js = client.get("/js/chains.js").text
    logo_files = dict(re.findall(r'(\w+): "([\w.]+\.(?:svg|png))"', chains_js))

    assert {chain["slug"] for chain in client.get("/api/chains").json()} == logo_files.keys()
    for file in logo_files.values():
        assert client.get(f"/icons/chains/{file}").status_code == 200


def test_api_routes_win_over_the_static_mount(client) -> None:
    assert client.get("/health").json()["status"] == "ok"
