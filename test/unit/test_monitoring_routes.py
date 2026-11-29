"""Tests for the Admin page's monitoring routes: schema, data checks, the PC, the refresh button."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from src.agent_platform.api.app import create_app
from src.agent_platform.api.monitoring_routes import (
    ChainFreshness,
    LinkInfo,
    RefreshRequest,
    infer_links,
    orphan_sql,
    referenced_sql,
    refresh_verdict,
)
from src.database_loader.migrate import GRANT_SQLS, SCHEMA_FILES
from test.unit.conftest import FakeGroceryDatabase
from test.unit.test_chat_routes import make_config

NOW = datetime.now(UTC)
TODAY = date(2026, 11, 29)

COLUMNS = [
    ("products", "table", 125_000, 125_000 * 100, "item_code", "bigint", True, 0.0, -1.0),
    ("products", "table", 125_000, 125_000 * 100, "item_name", "text", False, 0.001, -0.9),
    ("products", "table", 125_000, 125_000 * 100, "item_name_en", "text", False, 0.8, -0.2),
    ("stores", "table", 900, 900 * 100, "chain_id", "bigint", True, 0.0, 11.0),
    ("stores", "table", 900, 900 * 100, "store_id", "integer", True, 0.0, 400.0),
    ("chains", "table", 11, 11 * 100, "chain_id", "bigint", True, None, None),
    ("price_history", "table", 3_000_000, 3_000_000 * 100, "chain_id", "bigint", True, 0.0, 11.0),
    ("price_history", "table", 3_000_000, 3_000_000 * 100, "store_id", "integer", True, 0.0, 400.0),
    ("price_history", "table", 3_000_000, 3_000_000 * 100, "item_code", "bigint", True, 0.0, 60_000.0),
    ("latest_product_prices", "view", 0, 0 * 100, "item_code", "bigint", False, None, None),
]
CONSTRAINTS = [
    ("products", "p", "products_pkey", ["item_code"], None, []),
    ("stores", "p", "stores_pk", ["chain_id", "store_id"], None, []),
    ("chains", "p", "chains_pkey", ["chain_id"], None, []),
    ("price_history", "p", "price_history_pk", ["chain_id", "store_id", "item_code"], None, []),
    ("price_history", "f", "price_history_product_fk", ["item_code"], "products", ["item_code"]),
]
REQUEST = (4, NOW - timedelta(minutes=3), "pending", None, None, None, None)
HOST = ({"computer": "DESKTOP", "tasks": [{"name": "SmartGrocery-Refresh", "next_run": "2026-11-30T05:00:00+02:00"}]},
        NOW - timedelta(minutes=5))


def make_client(rows: dict) -> TestClient:
    database = FakeGroceryDatabase(rows=rows)
    app = create_app(config=make_config(), model=TestModel())
    with patch("src.agent_platform.api.app.AsyncGroceryDatabase", return_value=database):
        client = TestClient(app)
        client.__enter__()
    client.database = database
    return client


@pytest.fixture
def client():
    client = make_client({
        "format_type": COLUMNS,
        "c.contype": CONSTRAINTS,
        "comparable_cut_names": [(125_000, 3, 26_900, 15_000, 2_100, 400, 90_000)],
        "GROUP BY p.item_name_chain_id": [(7290027600007, "Shufersal", 24, 40_000, 9_000),
                                          (7290696200003, "Victory", None, 30_000, 0)],
        "'not set'": [("conflict", 50_000), ("single", 60_000)],
        "stores_without_prices": [(0, 2, 1, 5)],
        "AS per_product": [(1, 60_000), (2, 20_000), (3, 10_000)],
        '"grocery".': [(7,)],
        "FROM grocery.host_status": [HOST],
        "FROM grocery.refresh_requests": [REQUEST],
        "israel_today": [(7290027600007, "Shufersal", TODAY, TODAY),
                         (7290055700007, "Carrefour", TODAY - timedelta(days=1), TODAY)],
        "status, mode\nFROM grocery.etl_runs": [(9, NOW - timedelta(hours=8), NOW - timedelta(hours=7), "succeeded", "full")],
        "grocery.request_refresh()": [("queued", 5, None)],
    })
    yield client
    client.__exit__(None, None, None)


# ---------------------------------------------------------------- links
def test_links_by_name_go_to_the_table_that_owns_the_key() -> None:
    declared = [LinkInfo(table="price_history", columns=["item_code"], references_table="products",
                         references_columns=["item_code"], declared=True)]
    links = infer_links(
        {
            "products": ["item_code", "item_name"],
            "price_comparison": ["item_code", "cheapest_price"],
            "product_classification": ["item_code", "category"],
            "stores": ["chain_id", "store_id", "city"],
            "chains": ["chain_id", "display_name"],
            "price_history": ["chain_id", "store_id", "item_code"],
        },
        {
            "products": ["item_code"], "price_comparison": ["item_code"], "product_classification": ["item_code"],
            "stores": ["chain_id", "store_id"], "chains": ["chain_id"],
            "price_history": ["chain_id", "store_id", "item_code"],
        },
        declared,
    )
    pairs = {(link.table, link.references_table, link.declared) for link in links}

    assert ("price_history", "products", True) in pairs
    assert ("price_history", "stores", False) in pairs
    assert ("price_history", "chains", False) in pairs
    assert ("stores", "chains", False) in pairs
    # item_code is owned by products (the declared target), not price_comparison
    assert ("price_comparison", "products", False) in pairs
    assert not any(target == "price_comparison" for _, target, _ in pairs)
    # no duplicate of the declared link
    assert sum(1 for t, r, _ in pairs if (t, r) == ("price_history", "products")) == 1


def test_orphan_sql_quotes_catalog_names_and_joins_every_key_column() -> None:
    sql = orphan_sql(LinkInfo(table="price_history", columns=["chain_id", "store_id"], references_table="stores",
                              references_columns=["chain_id", "store_id"], declared=False))

    assert 'FROM "grocery"."price_history" AS t' in sql
    assert 'r."chain_id" = t."chain_id" AND r."store_id" = t."store_id"' in sql
    assert 't."chain_id" IS NOT NULL AND t."store_id" IS NOT NULL' in sql


def test_referenced_sql_counts_target_rows_with_a_match() -> None:
    sql = referenced_sql(LinkInfo(table="price_history", columns=["chain_id", "store_id"], references_table="stores",
                                  references_columns=["chain_id", "store_id"], declared=False))

    assert 'SELECT COUNT(*) FROM "grocery"."stores" AS r' in sql
    assert 'SELECT 1 FROM "grocery"."price_history" AS t WHERE t."chain_id" = r."chain_id" AND t."store_id" = r."store_id"' in sql


# ---------------------------------------------------------------- verdict
def fresh(name: str, up_to_date: bool) -> ChainFreshness:
    return ChainFreshness(chain_id=1, chain=name, latest_file=TODAY, up_to_date=up_to_date)


def test_verdict_says_whether_a_refresh_would_find_anything() -> None:
    assert refresh_verdict([fresh("A", True), fresh("B", True)], None, None) == (
        True, "Every chain already has today's files: a refresh would probably find nothing new.")
    can, text = refresh_verdict([fresh("A", True), fresh("B", False)], None, None)
    assert can and text.startswith("1 of 2 chains") and text.endswith(": B.")
    assert refresh_verdict([fresh("A", False)], None, None)[1].startswith("No chain has today's files")


def test_verdict_blocks_while_a_refresh_runs_or_waits() -> None:
    assert refresh_verdict([fresh("A", False)], 12, None) == (False, "Data refresh #12 is running now.")
    waiting = RefreshRequest(request_id=4, requested_at=NOW, status="pending", started_at=None,
                             finished_at=None, exit_code=None, note=None)
    assert refresh_verdict([fresh("A", False)], None, waiting) == (False, "Refresh request #4 is already pending.")


# ---------------------------------------------------------------- routes
def test_schema_lists_columns_keys_links_and_nulls(client) -> None:
    body = client.get("/api/admin/schema").json()
    tables = {t["name"]: t for t in body["tables"]}

    english = next(c for c in tables["products"]["columns"] if c["name"] == "item_name_en")
    assert english["null_percent"] == 80.0
    assert english["distinct"] == 25_000            # -0.2 of 125,000 rows
    history = {c["name"]: c["keys"] for c in tables["price_history"]["columns"]}
    assert history["item_code"] == ["PK", "FK"]
    assert history["store_id"] == ["PK", "link"]
    assert tables["latest_product_prices"]["kind"] == "view"
    assert tables["products"]["size_bytes"] == 12_500_000
    assert {"table": "price_history", "columns": ["chain_id", "store_id"], "references_table": "stores",
            "references_columns": ["chain_id", "store_id"], "declared": False} in body["links"]


def test_quality_reports_cut_names_prices_and_orphans(client) -> None:
    body = client.get("/api/admin/quality").json()

    assert (body["products"], body["cut_names"], body["comparable_cut_names"]) == (125_000, 26_900, 2_100)
    assert body["name_sources"][0] == {"chain_id": 7290027600007, "chain": "Shufersal", "cap": 24,
                                       "products": 40_000, "cut": 9_000}
    assert body["zero_or_negative_prices"] == 2 and body["stores_without_prices"] == 5
    assert [c["label"] for c in body["chain_coverage"]] == ["1", "2", "3"]
    # implicit links from tables with rows: price_history -> stores, price_history -> chains, stores -> chains
    assert {(o["table"], o["references_table"]) for o in body["orphans"]} == {
        ("price_history", "stores"), ("price_history", "chains"), ("stores", "chains")}
    assert all(o["rows"] == 7 for o in body["orphans"])
    # every link between tables gets its join figures; an enforced key never points nowhere
    links = {(link["table"], link["references_table"]): link for link in body["links"]}
    assert links[("price_history", "products")]["declared"] is True
    assert links[("price_history", "products")]["unmatched"] == 0
    assert links[("price_history", "stores")]["referenced"] == 7
    assert body["sparse_columns"] == [{"table": "products", "column": "item_name_en", "null_percent": 80.0}]
    # the slow checks get a longer timeout than the chat tools' 15 s
    assert any(o.get("statement_timeout_ms") for o in client.database.options)


def test_quality_is_kept_until_asked_again(client) -> None:
    client.get("/api/admin/quality")
    count = len(client.database.executed)
    client.get("/api/admin/quality")
    assert len(client.database.executed) == count
    client.get("/api/admin/quality?fresh=true")
    assert len(client.database.executed) > count


def test_host_returns_what_the_pc_reported_and_the_requests(client) -> None:
    body = client.get("/api/admin/host").json()

    assert body["payload"]["tasks"][0]["name"] == "SmartGrocery-Refresh"
    assert body["requests"][0]["status"] == "pending"


def test_host_before_the_pc_ever_reported() -> None:
    client = make_client({})
    body = client.get("/api/admin/host").json()
    client.__exit__(None, None, None)

    assert body == {"reported_at": None, "payload": None, "requests": []}


def test_refresh_check_lists_stale_chains_and_waits_for_the_open_request(client) -> None:
    body = client.get("/api/admin/refresh").json()

    assert body["israel_today"] == "2026-11-29"
    assert [c["up_to_date"] for c in body["chains"]] == [True, False]
    assert body["open_request"]["request_id"] == 4
    assert body["can_start"] is False


def test_refresh_post_queues_through_the_function_in_a_read_write_transaction(client) -> None:
    body = client.post("/api/admin/refresh").json()

    assert body["outcome"] == "queued" and body["request_id"] == 5
    assert "within a minute" in body["message"]
    index = next(i for i, (sql, _) in enumerate(client.database.executed) if "request_refresh()" in sql)
    assert client.database.options[index] == {"read_write": True}


def test_reader_may_only_execute_the_refresh_function() -> None:
    assert "16_monitoring.sql" in SCHEMA_FILES
    grants = [g for g in GRANT_SQLS if "request_refresh" in g]
    assert grants == ["GRANT EXECUTE ON FUNCTION {schema}.request_refresh() TO {name}"]
    assert not any("INSERT" in g for g in GRANT_SQLS)
