"""Create or update the database schema, and the chat service's read-only role.

    uv run python -m src.database_loader.migrate

Every schema file is idempotent (IF NOT EXISTS / OR REPLACE), so this runs on
every deployment: the home server's `migrate` service runs it before the app
starts, which is how a new image brings its schema changes with it.

After the schema, data/reference/store_locations.csv is loaded into
grocery.store_locations (src/database_loader/store_locations.py).

Connects with the DB_* settings (the owner of the database). The read-only
role is created only when GROCERY_READER_USER and GROCERY_READER_PASSWORD are
set; the chat service connects as that role through REMOTE_DB_*.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from psycopg import sql

from src.database_loader.connection import get_connection
from src.database_loader.store_locations import load_store_locations

LOGGER = logging.getLogger(__name__)

SQL_DIRECTORY = Path(__file__).resolve().parents[2] / "sql"

# Schema only, in order. 03/04 are loads and 06/07 hold no schema.
# A new schema file is added here, so the next deployment applies it.
SCHEMA_FILES = (
    "01_create_schema.sql",
    "02_create_tables.sql",
    "05_indexes.sql",
    "08_add_item_name_en.sql",
    "10_analytics_layer.sql",
    "11_etl_monitoring.sql",
    "12_price_history.sql",
    "13_product_chain_names.sql",
    "14_product_external_data.sql",
    "15_chains.sql",
    "16_monitoring.sql",
    "17_store_locations.sql",
)

SCHEMA_NAME = "grocery"
READER_USER_ENV = "GROCERY_READER_USER"
READER_PASSWORD_ENV = "GROCERY_READER_PASSWORD"

APPLYING_LOG = "Applying %s"
READER_LOG = "Read-only role %s is ready"
NO_READER_LOG = "%s/%s not set: no read-only role created"
DONE_LOG = "Schema is up to date"

CREATE_ROLE_SQL = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = {name_literal}) THEN
        CREATE ROLE {name} LOGIN;
    END IF;
END
$$;
"""
GRANT_SQLS = (
    "ALTER ROLE {name} WITH LOGIN PASSWORD {password}",
    "ALTER ROLE {name} SET default_transaction_read_only = on",
    "GRANT USAGE ON SCHEMA {schema} TO {name}",
    "GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {name}",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} GRANT SELECT ON TABLES TO {name}",
    # Read-only access to database statistics, for the Admin page (built-in role)
    "GRANT pg_monitor TO {name}",
    # The Admin page's "Refresh data" button: queues a request, nothing else (sql/16_monitoring.sql)
    "GRANT EXECUTE ON FUNCTION {schema}.request_refresh() TO {name}",
)


def apply_schema(connection) -> None:
    """Run every schema file, in order."""

    for file_name in SCHEMA_FILES:
        LOGGER.info(APPLYING_LOG, file_name)
        connection.execute((SQL_DIRECTORY / file_name).read_text(encoding="utf-8"))


def ensure_reader_role(connection, user: str, password: str) -> None:
    """Create the read-only role if needed and give it SELECT on the schema."""

    name = sql.Identifier(user)
    connection.execute(
        sql.SQL(CREATE_ROLE_SQL).format(name=name, name_literal=sql.Literal(user))
    )
    for statement in GRANT_SQLS:
        connection.execute(
            sql.SQL(statement).format(
                name=name,
                password=sql.Literal(password),
                schema=sql.Identifier(SCHEMA_NAME),
            )
        )
    LOGGER.info(READER_LOG, user)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with get_connection() as connection:
        connection.autocommit = True
        apply_schema(connection)
        load_store_locations(connection)
        user = os.getenv(READER_USER_ENV, "").strip()
        password = os.getenv(READER_PASSWORD_ENV, "")
        if user and password:
            ensure_reader_role(connection, user, password)
        else:
            LOGGER.info(NO_READER_LOG, READER_USER_ENV, READER_PASSWORD_ENV)
    LOGGER.info(DONE_LOG)


if __name__ == "__main__":
    main()
