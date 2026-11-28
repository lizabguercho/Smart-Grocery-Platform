from datetime import date

from src.data_extraction.models import Store
from src.database_loader.loader import (
    CLOSED_PRICES_SQL,
    CORRECTED_PRICES_SQL,
    DROP_INCOMING_PRICES_SQL,
    INCOMING_PRICES_SQL,
    OPENED_PRICES_SQL,
    UNCHANGED_PRICES_SQL,
    PriceChanges,
    clear_staging,
    load_product_prices,
    load_products,
    load_stores,
)


def test_load_products_upserts_from_staging(patch_loader_connection) -> None:
    _, cursor = patch_loader_connection
    cursor.fetchone_value = (12,)

    load_products()

    insert_sql, _ = cursor.executed[0]
    count_sql, _ = cursor.executed[1]

    assert "INSERT INTO grocery.products" in insert_sql
    assert "ON CONFLICT (item_code)" in insert_sql
    assert "SELECT COUNT(*)" in count_sql
    assert "FROM grocery.products" in count_sql


def test_load_product_prices_applies_each_staged_date_in_order(patch_loader_connection) -> None:
    _, cursor = patch_loader_connection
    cursor.fetchall_value = [(date(2026, 11, 27),), (date(2026, 11, 28),)]

    load_product_prices()

    statements = [sql for sql, _ in cursor.executed]
    assert "SELECT DISTINCT extraction_date" in statements[0]
    dated = [params for sql, params in cursor.executed if sql == INCOMING_PRICES_SQL]
    assert dated == [(date(2026, 11, 27),), (date(2026, 11, 28),)]
    first_date = statements[1:8]
    assert first_date == [
        DROP_INCOMING_PRICES_SQL, INCOMING_PRICES_SQL, UNCHANGED_PRICES_SQL,
        CORRECTED_PRICES_SQL, CLOSED_PRICES_SQL, OPENED_PRICES_SQL, DROP_INCOMING_PRICES_SQL,
    ]


def test_load_product_prices_counts_changes(patch_loader_connection) -> None:
    _, cursor = patch_loader_connection
    cursor.fetchall_value = [(date(2026, 11, 28),)]
    cursor.rowcount = 5  # the fake reports 5 rows for every statement

    changes = load_product_prices()

    # 5 opened periods, of which 5 replace a closed one: 0 brand new
    assert changes == PriceChanges(unchanged=5, changed=5, corrected=5, new=0)


def test_price_history_only_writes_rows_when_the_price_changes() -> None:
    assert "INSERT" not in UNCHANGED_PRICES_SQL
    assert "IS NOT DISTINCT FROM" in UNCHANGED_PRICES_SQL
    assert "SET valid_to = i.seen_on" in CLOSED_PRICES_SQL
    assert "INSERT INTO grocery.price_history" in OPENED_PRICES_SQL
    assert "h.valid_to IS NULL" in OPENED_PRICES_SQL


def test_clear_staging_truncates_staging_table(patch_loader_connection) -> None:
    _, cursor = patch_loader_connection

    clear_staging()

    sql, _ = cursor.executed[0]
    assert "TRUNCATE TABLE grocery.products_staging" in sql


def test_load_stores_upserts_store_rows(patch_loader_connection, store: Store) -> None:
    _, cursor = patch_loader_connection
    cursor.fetchone_value = (1,)

    load_stores([store])

    insert_sql, rows = cursor.executed[0]
    count_sql, _ = cursor.executed[1]

    assert "INSERT INTO grocery.stores" in insert_sql
    assert "ON CONFLICT (chain_id, store_id)" in insert_sql
    assert rows == [
        (
            store.chain_id,
            store.store_id,
            store.chain_name,
            store.sub_chain_id,
            store.sub_chain_name,
            store.bikoret_no,
            store.store_type,
            store.store_name,
            store.address,
            store.city,
            store.zip_code,
            store.source_file,
            store.extraction_date,
        )
    ]
    assert "FROM grocery.stores" in count_sql


def test_load_stores_skips_rows_missing_keys(
    patch_loader_connection, store: Store
) -> None:
    _, cursor = patch_loader_connection
    cursor.fetchone_value = (0,)
    incomplete = Store(
        chain_id=None,
        chain_name=store.chain_name,
        sub_chain_id=store.sub_chain_id,
        sub_chain_name=store.sub_chain_name,
        store_id=store.store_id,
        bikoret_no=store.bikoret_no,
        store_type=store.store_type,
        store_name=store.store_name,
        address=store.address,
        city=store.city,
        zip_code=store.zip_code,
        source_file=store.source_file,
        extraction_date=store.extraction_date,
    )

    load_stores([incomplete])

    insert_sql, rows = cursor.executed[0]
    assert "INSERT INTO grocery.stores" in insert_sql
    assert rows == []
