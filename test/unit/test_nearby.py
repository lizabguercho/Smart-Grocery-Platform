"""Tests for nearby search: basket ranking, the store-location file, and the web routes (fake database)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from src.agent_platform.api.app import create_app
from src.agent_platform.api.web_routes import FRESH_PRICE_DAYS
from src.agent_platform.grocery.nearby import ItemPrice, NearbyStore, price_basket
from src.database_loader.store_locations import (
    CSV_COLUMNS,
    StoreLocationFileError,
    load_store_locations,
    read_store_locations,
)
from test.unit.conftest import FakeGroceryDatabase
from test.unit.test_chat_routes import make_config

SHUFERSAL, RAMI_LEVY, VICTORY = 7290027600007, 7290058140886, 7290696200003
MILK, BREAD, EGGS = 7290004127329, 7290000041445, 7290112344724


def store_row(chain_id: int, store_id: int, distance_km: float, precision: str = "address") -> tuple:
    return (chain_id, store_id, "Chain", None, f"Store {store_id}", "1 Herzl", "Tel Aviv",
            32.08, 34.78, precision, distance_km)


def store(chain_id: int, store_id: int, distance_km: float) -> NearbyStore:
    return NearbyStore.from_row(store_row(chain_id, store_id, distance_km))


def price(chain_id: int, store_id: int, item_code: int, value: str) -> ItemPrice:
    return ItemPrice(chain_id, store_id, item_code, Decimal(value))


# ---------------------------------------------------------------- ranking

def test_complete_baskets_come_first_then_fewest_missing_then_cheapest() -> None:
    stores = [store(SHUFERSAL, 1, 1.0), store(RAMI_LEVY, 2, 4.0), store(VICTORY, 3, 2.0)]
    prices = [
        # Shufersal: cheapest, but no eggs
        price(SHUFERSAL, 1, MILK, "5.00"), price(SHUFERSAL, 1, BREAD, "6.00"),
        # Rami Levy: everything, 20.00
        price(RAMI_LEVY, 2, MILK, "6.00"), price(RAMI_LEVY, 2, BREAD, "7.00"), price(RAMI_LEVY, 2, EGGS, "7.00"),
        # Victory: everything, 21.00
        price(VICTORY, 3, MILK, "6.00"), price(VICTORY, 3, BREAD, "7.00"), price(VICTORY, 3, EGGS, "8.00"),
    ]

    result = price_basket([MILK, BREAD, EGGS], stores, prices)

    assert [b.store.chain_id for b in result.stores] == [RAMI_LEVY, VICTORY, SHUFERSAL]
    assert result.stores[0].total == Decimal("20.00") and result.stores[0].complete
    assert result.stores[2].missing == (EGGS,)
    # 5 (Shufersal milk) + 6 (Shufersal bread) + 7 (Rami Levy eggs)
    assert result.split_total == Decimal("18.00")
    assert result.unavailable == ()


def test_equal_totals_go_to_the_nearer_store() -> None:
    stores = [store(VICTORY, 3, 6.0), store(RAMI_LEVY, 2, 2.0)]
    prices = [price(VICTORY, 3, MILK, "5.90"), price(RAMI_LEVY, 2, MILK, "5.90")]

    result = price_basket([MILK], stores, prices)

    assert [b.store.chain_id for b in result.stores] == [RAMI_LEVY, VICTORY]


def test_equal_totals_go_to_a_precise_location_before_a_town_centre() -> None:
    town_centre = NearbyStore.from_row(store_row(VICTORY, 3, 0.0, "city"))
    on_its_street = store(RAMI_LEVY, 2, 1.5)
    prices = [price(VICTORY, 3, MILK, "5.90"), price(RAMI_LEVY, 2, MILK, "5.90")]

    result = price_basket([MILK], [town_centre, on_its_street], prices)

    assert [b.store.chain_id for b in result.stores] == [RAMI_LEVY, VICTORY]


def test_item_sold_nowhere_nearby_leaves_no_split_total() -> None:
    result = price_basket([MILK, EGGS], [store(SHUFERSAL, 1, 1.0)], [price(SHUFERSAL, 1, MILK, "5.00")])

    assert result.unavailable == (EGGS,)
    assert result.split_total is None


def test_repeated_items_count_once_and_prices_for_other_items_are_ignored() -> None:
    result = price_basket(
        [MILK, MILK], [store(SHUFERSAL, 1, 1.0)],
        [price(SHUFERSAL, 1, MILK, "5.00"), price(SHUFERSAL, 1, BREAD, "6.00")],
    )

    assert result.stores[0].total == Decimal("5.00")
    assert result.stores[0].prices == {MILK: Decimal("5.00")}


# ---------------------------------------------------------------- store-location file

def write_csv(tmp_path: Path, *rows: str, header: str = ",".join(CSV_COLUMNS)) -> Path:
    path = tmp_path / "store_locations.csv"
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def test_reads_a_valid_file(tmp_path) -> None:
    path = write_csv(tmp_path, f"{SHUFERSAL},756,31.94,34.84,address,osm", f"{VICTORY},12,32.08,34.78,city,cbs")

    locations = read_store_locations(path)

    assert [(loc.chain_id, loc.store_id, loc.precision) for loc in locations] == [
        (SHUFERSAL, 756, "address"), (VICTORY, 12, "city")]


@pytest.mark.parametrize("rows, header", [
    ((f"{SHUFERSAL},756,31.94,34.84,exact,osm",), None),          # unknown precision
    ((f"{SHUFERSAL},756,131.94,34.84,address,osm",), None),       # latitude out of range
    ((f"{SHUFERSAL},756,north,34.84,address,osm",), None),        # not a number
    ((f"{SHUFERSAL},756,31.9,34.8,address,osm",) * 2, None),      # duplicate store
    ((), "chain_id,store_id,lat,lon,precision,source"),            # wrong columns
])
def test_rejects_a_bad_file(tmp_path, rows, header) -> None:
    path = write_csv(tmp_path, *rows, **({"header": header} if header else {}))

    with pytest.raises(StoreLocationFileError):
        read_store_locations(path)


def test_load_replaces_the_table_in_one_transaction(tmp_path) -> None:
    path = write_csv(tmp_path, f"{SHUFERSAL},756,31.94,34.84,address,osm")
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value

    assert load_store_locations(connection, path) == 1

    connection.transaction.assert_called_once()
    assert "DELETE FROM grocery.store_locations" in cursor.execute.call_args.args[0]
    assert cursor.executemany.call_args.args[1] == [(SHUFERSAL, 756, 31.94, 34.84, "address", "osm")]


def test_load_without_a_file_leaves_the_table_alone(tmp_path) -> None:
    connection = MagicMock()

    assert load_store_locations(connection, tmp_path / "missing.csv") is None
    connection.transaction.assert_not_called()


def test_the_committed_file_is_valid() -> None:
    from src.database_loader.store_locations import STORE_LOCATIONS_PATH

    read_store_locations(STORE_LOCATIONS_PATH)


# ---------------------------------------------------------------- routes

PRICES_FRAGMENT = "lp.item_price"
STORES_FRAGMENT = "ORDER BY distance_km, chain_id"
NAMES_FRAGMENT = "SELECT item_code, item_name, item_name_en"


@pytest.fixture
def client():
    database = FakeGroceryDatabase(rows={
        PRICES_FRAGMENT: [
            (SHUFERSAL, 1, MILK, Decimal("5.90")), (SHUFERSAL, 1, BREAD, Decimal("7.00")),
            (RAMI_LEVY, 2, MILK, Decimal("5.50")),
        ],
        STORES_FRAGMENT: [store_row(SHUFERSAL, 1, 0.8), store_row(RAMI_LEVY, 2, 3.2, "city")],
        NAMES_FRAGMENT: [(MILK, "חלב 3%", "Milk 3%", "Tnuva"), (BREAD, "לחם", "Bread", "Angel")],
        "LEFT JOIN grocery.store_locations": [
            (SHUFERSAL, 1, "Shufersal", "Sheli", "Sheli Beer Yaakov", "17 Yitzhak Shamir", "2530", "7030336",
             31.94, 34.84, "address"),
            (VICTORY, 3, "Victory", None, "Victory Herzl", "7 Herzl", "Beit Shemesh", None, None, None, None),
        ],
    })
    app = create_app(config=make_config(), model=TestModel())
    with (
        patch("src.agent_platform.api.app.AsyncGroceryDatabase", return_value=database),
        TestClient(app) as test_client,
    ):
        test_client.database = database
        yield test_client


def test_all_stores_includes_stores_without_a_location(client) -> None:
    body = client.get("/api/stores").json()

    assert [s["store_id"] for s in body] == [1, 3]
    assert body[1]["latitude"] is None and body[1]["precision"] is None


def test_nearby_stores_passes_location_and_radius(client) -> None:
    body = client.get("/api/stores/nearby", params={"lat": 32.08, "lon": 34.78, "radius_km": 5}).json()

    assert [s["chain_id"] for s in body] == [SHUFERSAL, RAMI_LEVY]
    assert body[1]["precision"] == "city"
    assert (body[0]["chain"], body[0]["chain_label"]) == ("shufersal", "Shufersal")
    assert client.database.params_for(STORES_FRAGMENT) == (32.08, 34.78, 5)


@pytest.mark.parametrize("radius", [0.2, 0.5, 1])
def test_walking_range_leaves_out_stores_placed_at_a_town_centre(client, radius) -> None:
    body = client.get("/api/stores/nearby", params={"lat": 32.08, "lon": 34.78, "radius_km": radius}).json()

    assert [s["chain_id"] for s in body] == [SHUFERSAL]
    assert client.database.params_for(STORES_FRAGMENT) == (32.08, 34.78, radius)


def test_walking_range_basket_ignores_town_centre_stores(client) -> None:
    body = client.post("/api/basket/nearby", json={
        "item_codes": [MILK], "latitude": 32.08, "longitude": 34.78, "radius_km": 0.5,
    }).json()

    assert [s["store"]["chain_id"] for s in body["stores"]] == [SHUFERSAL]
    assert body["radius_km"] == 0.5


@pytest.mark.parametrize("params", [
    {"lat": 32.08, "lon": 34.78, "radius_km": 7},     # not one of the offered radii
    {"lat": 32.08, "lon": 34.78, "radius_km": 0.3},
    {"lat": 132.0, "lon": 34.78},                     # latitude out of range
    {"lon": 34.78},                                   # no latitude
])
def test_nearby_stores_rejects_bad_parameters(client, params) -> None:
    assert client.get("/api/stores/nearby", params=params).status_code == 422


def test_product_nearby_is_cheapest_first_with_fresh_prices_only(client) -> None:
    body = client.get(f"/api/products/{MILK}/stores", params={"lat": 32.08, "lon": 34.78, "radius_km": 5}).json()

    assert body["item_name_en"] == "Milk 3%"
    # The fake returns bread too; only the requested product is kept.
    assert [(s["store"]["chain_id"], s["price"]) for s in body["stores"]] == [(RAMI_LEVY, 5.5), (SHUFERSAL, 5.9)]
    params = client.database.params_for(PRICES_FRAGMENT)
    assert params[3] == [MILK] and params[4] == FRESH_PRICE_DAYS


def test_basket_nearby_ranks_complete_stores_first(client) -> None:
    body = client.post("/api/basket/nearby", json={
        "item_codes": [MILK, BREAD, MILK], "latitude": 32.08, "longitude": 34.78, "radius_km": 10,
    }).json()

    assert [i["item_code"] for i in body["items"]] == [MILK, BREAD]
    first, second = body["stores"]
    assert first["store"]["chain_id"] == SHUFERSAL and first["complete"] and first["total"] == pytest.approx(12.9)
    assert second["missing"] == [BREAD] and second["items_found"] == 1
    assert body["split_total"] == pytest.approx(12.5)
    assert body["unavailable"] == []


@pytest.mark.parametrize("payload", [
    {"item_codes": [], "latitude": 32.08, "longitude": 34.78},
    {"item_codes": list(range(1, 102)), "latitude": 32.08, "longitude": 34.78},
    {"item_codes": [MILK], "latitude": 32.08, "longitude": 34.78, "radius_km": 50},
])
def test_basket_nearby_rejects_bad_requests(client, payload) -> None:
    assert client.post("/api/basket/nearby", json=payload).status_code == 422


def test_no_store_in_range_skips_the_price_query() -> None:
    database = FakeGroceryDatabase(rows={})
    app = create_app(config=make_config(), model=TestModel())
    with (
        patch("src.agent_platform.api.app.AsyncGroceryDatabase", return_value=database),
        TestClient(app) as test_client,
    ):
        body = test_client.post("/api/basket/nearby", json={
            "item_codes": [MILK], "latitude": 29.55, "longitude": 34.95, "radius_km": 5,
        }).json()

    assert body["stores"] == [] and body["split_total"] is None and body["unavailable"] == [MILK]
    assert not any(PRICES_FRAGMENT in sql for sql, _ in database.executed)
