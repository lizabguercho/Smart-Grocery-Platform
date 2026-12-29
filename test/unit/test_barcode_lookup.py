"""Tests for looking a product up by its barcode, as the scanner does (fake database)."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from src.agent_platform.api.app import create_app
from test.unit.conftest import FakeGroceryDatabase
from test.unit.test_chat_routes import make_config

SHUFERSAL, RAMI_LEVY = 7290027600007, 7290058140886
COTTAGE = 7290004127329
UPC_COLA = 49000050103  # printed as the 12-digit UPC-A 049000050103
BY_CODE = "WHERE p.item_code = %s"
SEARCH = "translate(p.item_name"


def product_row(item_code: int) -> tuple:
    return (item_code, "קוטג' 5%", "Cottage cheese 5%", "Tnuva", Decimal("5.50"),
            [[SHUFERSAL, "5.90"], [RAMI_LEVY, "5.50"]])


@pytest.fixture
def client():
    database = FakeGroceryDatabase(rows={})
    app = create_app(config=make_config(), model=TestModel())
    with (
        patch("src.agent_platform.api.app.AsyncGroceryDatabase", return_value=database),
        TestClient(app) as test_client,
    ):
        test_client.database = database
        yield test_client


def test_barcode_returns_the_product_with_its_chain_prices(client) -> None:
    client.database.rows[BY_CODE] = [product_row(COTTAGE)]

    body = client.get(f"/api/products/barcode/{COTTAGE}").json()

    assert body["item_code"] == COTTAGE and body["item_name_en"] == "Cottage cheese 5%"
    assert body["prices"] == [{"chain": "shufersal", "price": 5.9}, {"chain": "rami_levy", "price": 5.5}]
    assert body["best_price"] == 5.5
    assert client.database.params_for(BY_CODE) == (COTTAGE,)


@pytest.mark.parametrize("scanned", ["049000050103", "0049000050103", "49000050103"])
def test_leading_zeros_reach_the_same_product(client, scanned) -> None:
    client.database.rows[BY_CODE] = [product_row(UPC_COLA)]

    assert client.get(f"/api/products/barcode/{scanned}").status_code == 200
    assert client.database.params_for(BY_CODE) == (UPC_COLA,)


def test_unknown_barcode_is_404_with_a_message(client) -> None:
    response = client.get("/api/products/barcode/7290000000001")

    assert response.status_code == 404
    assert response.json()["code"] == "product_not_found"
    assert "7290000000001" in response.json()["message"]


@pytest.mark.parametrize("code", ["12345", "123456789012345", "72900abc27329", "-7290004127329"])
def test_not_a_barcode_is_refused(client, code) -> None:
    assert client.get(f"/api/products/barcode/{code}").status_code == 422


def test_search_by_digits_drops_leading_zeros(client) -> None:
    client.database.rows[BY_CODE] = [product_row(UPC_COLA)]

    body = client.get("/api/products", params={"q": "049000050103"}).json()

    assert [p["item_code"] for p in body] == [UPC_COLA]
    assert client.database.params_for(BY_CODE) == ("49000050103",)


def test_a_number_too_long_for_a_barcode_finds_nothing(client) -> None:
    response = client.get("/api/products", params={"q": "9" * 25})

    assert (response.status_code, response.json()) == (200, [])
    assert not any(BY_CODE in sql for sql, _ in client.database.executed)


def test_search_by_name_trims_the_query(client) -> None:
    client.get("/api/products", params={"q": "  חלב "})

    assert client.database.params_for(SEARCH)[0] == ["%חלב%"]
