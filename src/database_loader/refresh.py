"""Download the latest files of every chain, load them, rebuild the analytics.

    uv run python -m src.database_loader.refresh            # everything
    uv run python -m src.database_loader.refresh --sample   # a few files per chain

Stores first (prices refer to them), then full prices, for Shufersal, Rami Levy
and Victory, then sql/refresh_analytics.sql. A chain that fails is logged and
skipped, so one unreachable site does not leave the others stale; the exit code
is non-zero if anything failed.

On the home server: `docker compose run --rm etl` (see deploy/home-server).
"""

from __future__ import annotations

import argparse
import logging
import sys

from src.database_loader.connection import get_connection
from src.database_loader.migrate import SQL_DIRECTORY
from src.etl.cli import main as run_etl
from src.etl.enums import Chain, ExtractType

LOGGER = logging.getLogger(__name__)

REFRESH_SQL_FILE = "refresh_analytics.sql"
EXTRACT_ORDER = (ExtractType.STORES, ExtractType.PRICES_FULL)

STEP_LOG = "== %s / %s =="
STEP_FAILED_LOG = "%s / %s failed; continuing with the next step"
ANALYTICS_LOG = "Rebuilding chain_prices and price_comparison"
SUMMARY_LOG = "Refresh finished with %d failed step(s): %s"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Load only the ETL's default few files per chain (a quick test).",
    )
    parser.add_argument(
        "--analytics-only",
        action="store_true",
        help="Skip the downloads; only rebuild the analytical tables.",
    )
    return parser


def refresh_analytics() -> None:
    """Rebuild the analytical tables from the latest loaded prices."""

    LOGGER.info(ANALYTICS_LOG)
    with get_connection() as connection:
        connection.autocommit = True
        connection.execute((SQL_DIRECTORY / REFRESH_SQL_FILE).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    failed: list[str] = []
    if not args.analytics_only:
        for chain in Chain:
            for extract in EXTRACT_ORDER:
                LOGGER.info(STEP_LOG, chain.value, extract.value)
                etl_args = ["--chain", chain.value, "--extract", extract.value]
                if not args.sample:
                    etl_args.append("--full")
                try:
                    run_etl(etl_args)
                except Exception:  # one chain's failure must not stop the others
                    LOGGER.exception(STEP_FAILED_LOG, chain.value, extract.value)
                    failed.append(f"{chain.value}/{extract.value}")
    refresh_analytics()
    if failed:
        LOGGER.error(SUMMARY_LOG, len(failed), ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
