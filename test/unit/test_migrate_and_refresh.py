"""Tests for the schema migration and the data refresh (no live database, no downloads)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.database_loader import migrate, refresh
from src.etl.enums import Chain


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
    assert "price_comparison" in executed[-1]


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


def test_refresh_loads_stores_then_prices_for_every_chain_then_analytics() -> None:
    with (
        patch.object(refresh, "run_etl") as run_etl,
        patch.object(refresh, "refresh_analytics") as analytics,
    ):
        code = refresh.main([])

    calls = [call.args[0] for call in run_etl.call_args_list]
    assert code == 0
    assert len(calls) == 2 * len(Chain)
    assert calls[0] == ["--chain", "shufersal", "--extract", "stores", "--full"]
    assert calls[1] == ["--chain", "shufersal", "--extract", "prices_full", "--full"]
    analytics.assert_called_once()


def test_refresh_keeps_going_when_one_chain_fails() -> None:
    def fail_on_victory(args):
        if "victory" in args:
            raise ConnectionError("site down")

    with (
        patch.object(refresh, "run_etl", side_effect=fail_on_victory),
        patch.object(refresh, "refresh_analytics") as analytics,
    ):
        code = refresh.main(["--sample"])

    assert code == 1
    analytics.assert_called_once()


def test_analytics_only_skips_downloads() -> None:
    with (
        patch.object(refresh, "run_etl") as run_etl,
        patch.object(refresh, "refresh_analytics"),
    ):
        refresh.main(["--analytics-only"])

    run_etl.assert_not_called()
