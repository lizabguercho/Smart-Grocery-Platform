"""Tests for the schema migration and the data refresh (no live database, no downloads)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.database_loader import migrate, refresh
from src.etl.enums import Chain, ExtractType
from src.product_classification.category_model import ModelNotFoundError


def test_every_schema_file_exists_and_is_idempotent() -> None:
    for file_name in migrate.SCHEMA_FILES:
        text = (migrate.SQL_DIRECTORY / file_name).read_text(encoding="utf-8")
        for line in text.upper().splitlines():
            stripped = line.strip()
            if stripped.startswith(("CREATE TABLE", "CREATE SCHEMA", "CREATE INDEX", "CREATE EXTENSION")):
                assert "IF NOT EXISTS" in stripped, f"{file_name}: {line}"
            if stripped.startswith("CREATE VIEW"):
                raise AssertionError(f"{file_name}: use CREATE OR REPLACE VIEW")


def test_apply_schema_runs_the_files_in_order() -> None:
    connection = MagicMock()

    migrate.apply_schema(connection)

    executed = [call.args[0] for call in connection.execute.call_args_list]
    assert len(executed) == len(migrate.SCHEMA_FILES)
    assert "CREATE SCHEMA IF NOT EXISTS grocery" in executed[0]
    # The views already read price_history when the old product_prices table is converted.
    conversion = migrate.SCHEMA_FILES.index("12_price_history.sql")
    assert executed.index(next(sql for sql in executed if "latest_product_prices" in sql)) < conversion
    assert "DROP TABLE grocery.product_prices" in executed[conversion]
    # Per-chain names and external data come after the products table exists.
    assert "grocery.product_chain_names" in executed[migrate.SCHEMA_FILES.index("13_product_chain_names.sql")]
    assert "grocery.product_external_data" in executed[migrate.SCHEMA_FILES.index("14_product_external_data.sql")]
    # The chains table and the new price_comparison columns come after the analytics layer.
    assert "CREATE TABLE IF NOT EXISTS grocery.chains" in executed[migrate.SCHEMA_FILES.index("15_chains.sql")]
    assert "ADD COLUMN IF NOT EXISTS cheapest_chain_ids" in executed[migrate.SCHEMA_FILES.index("15_chains.sql")]
    # The refresh button's function reads etl_runs, so it comes after the monitoring tables.
    assert "FUNCTION grocery.request_refresh()" in executed[migrate.SCHEMA_FILES.index("16_monitoring.sql")]
    assert "grocery.store_locations" in executed[-1]


def test_reader_role_gets_only_select_and_a_read_only_default() -> None:
    connection = MagicMock()

    migrate.ensure_reader_role(connection, "grocery_reader", "s3cret")

    statements = " ".join(
        call.args[0].as_string(None) if hasattr(call.args[0], "as_string") else str(call.args[0])
        for call in connection.execute.call_args_list
    )
    assert "GRANT SELECT ON ALL TABLES" in statements
    assert "default_transaction_read_only = on" in statements
    assert "INSERT" not in statements and "ALL PRIVILEGES" not in statements


@pytest.fixture
def recorder():
    """No database: a recorder whose writes go nowhere."""

    fake = MagicMock()
    fake.__enter__.return_value = fake
    with patch.object(refresh, "RefreshRecorder", return_value=fake):
        yield fake


@pytest.fixture(autouse=True)
def no_classification():
    """The category step is tested on its own; here it succeeds and does nothing."""

    with patch.object(refresh, "classify_new_products", return_value=0) as classify:
        yield classify


def test_refresh_loads_stores_then_prices_for_every_chain_then_analytics(recorder, no_classification) -> None:
    with (
        patch.object(refresh, "run_step") as run_step,
        patch.object(refresh, "refresh_analytics") as analytics,
    ):
        code = refresh.main([])

    calls = [(call.args[0], call.args[1], call.args[2]) for call in run_step.call_args_list]
    assert code == 0
    assert len(calls) == 2 * len(Chain)
    assert calls[0] == (Chain.SHUFERSAL, ExtractType.STORES, False)
    assert calls[1] == (Chain.SHUFERSAL, ExtractType.PRICES_FULL, False)
    analytics.assert_called_once()
    no_classification.assert_called_once()
    recorder.start_run.assert_called_once_with("full", steps_total=2 * len(Chain) + 2)
    recorder.finish_run.assert_called_once_with([])


def test_refresh_keeps_going_when_one_chain_fails(recorder) -> None:
    def fail_on_victory(chain, *_):
        if chain is Chain.VICTORY:
            raise ConnectionError("site down")

    with (
        patch.object(refresh, "run_step", side_effect=fail_on_victory),
        patch.object(refresh, "refresh_analytics") as analytics,
    ):
        code = refresh.main(["--sample"])

    assert code == 1
    analytics.assert_called_once()
    recorder.start_run.assert_called_once_with("sample", steps_total=2 * len(Chain) + 2)
    recorder.finish_run.assert_called_once_with(["victory/stores", "victory/prices_full"])


def test_analytics_only_skips_downloads(recorder) -> None:
    with (
        patch.object(refresh, "run_step") as run_step,
        patch.object(refresh, "refresh_analytics"),
    ):
        refresh.main(["--analytics-only"])

    run_step.assert_not_called()
    recorder.start_run.assert_called_once_with("analytics-only", steps_total=2)


def test_missing_category_model_fails_only_that_step(recorder, no_classification) -> None:
    no_classification.side_effect = ModelNotFoundError("no saved category model")
    with (
        patch.object(refresh, "run_step"),
        patch.object(refresh, "refresh_analytics") as analytics,
    ):
        code = refresh.main([])

    assert code == 1
    analytics.assert_called_once()
    recorder.finish_run.assert_called_once_with(["categories"])


def test_full_refresh_lifts_the_file_limits() -> None:
    with patch.object(refresh, "PipelineFactory") as factory:
        refresh.run_step(Chain.RAMI_LEVY, ExtractType.PRICES_FULL, False, MagicMock())

    options = factory.create.call_args.args[2]
    assert options.max_files is None and options.max_pages is None
