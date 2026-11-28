"""Download the latest files of every chain, load them, rebuild the analytics.

    uv run python -m src.database_loader.refresh            # everything
    uv run python -m src.database_loader.refresh --sample   # a few files per chain

Stores first (prices refer to them), then full prices, for every `Chain`
(Shufersal, Rami Levy, Victory, Yochananof, Osher Ad, Tiv Taam, Keshet Teamim,
Mahsanei HaShuk), then sql/refresh_analytics.sql, then the saved category model
classifies comparable products that have no category yet (src/database_loader/classify.py;
it never retrains). A chain that fails is logged and
skipped, so one unreachable site does not leave the others stale; the exit code
is non-zero if anything failed.

Every run, step and batch is recorded in grocery.etl_runs / etl_steps /
etl_batches (src/database_loader/progress.py), which the Admin page shows live.

On the home server: `docker compose run --rm etl` (see deploy/home-server).
"""

from __future__ import annotations

import argparse
import logging
import sys

from src.database_loader.classify import classify_new_products
from src.database_loader.connection import get_connection
from src.database_loader.migrate import SQL_DIRECTORY
from src.database_loader.progress import RefreshRecorder
from src.etl.constants import DEFAULT_FILES_PER_BATCH
from src.etl.enums import Chain, ExtractType
from src.etl.factory import PipelineFactory
from src.etl.options import PipelineOptions
from src.etl.protocols import PipelineObserver

LOGGER = logging.getLogger(__name__)

REFRESH_SQL_FILE = "refresh_analytics.sql"
EXTRACT_ORDER = (ExtractType.STORES, ExtractType.PRICES_FULL)

STEP_LOG = "== %s / %s =="
STEP_FAILED_LOG = "%s / %s failed; continuing with the next step"
ANALYTICS_LOG = "Rebuilding chain_prices and price_comparison"
SUMMARY_LOG = "Refresh finished with %d failed step(s): %s"

ANALYTICS_STEP = ("all", "analytics")
CATEGORIES_STEP = ("all", "categories")  # recorded as the run's last step
CATEGORIES_FAILED_LOG = "Categories not updated: %s"


class RefreshMode:
    FULL = "full"
    SAMPLE = "sample"
    ANALYTICS_ONLY = "analytics-only"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Load only the ETL's default few files per chain (a quick test).",
    )
    parser.add_argument(
        "--files-per-batch",
        type=int,
        default=DEFAULT_FILES_PER_BATCH,
        help="Files parsed and loaded together (memory vs. number of batches).",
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


def run_step(
    chain: Chain,
    extract: ExtractType,
    sample: bool,
    observer: PipelineObserver,
    files_per_batch: int = DEFAULT_FILES_PER_BATCH,
) -> None:
    """Run one chain + dataset through the batched pipeline."""

    limits = {} if sample else {"max_files": None, "max_pages": None}
    options = PipelineOptions(files_per_batch=files_per_batch, **limits)
    PipelineFactory.create(chain, extract, options, observer=observer).run()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    steps = [] if args.analytics_only else [
        (chain, extract) for chain in Chain for extract in EXTRACT_ORDER
    ]
    mode = (
        RefreshMode.ANALYTICS_ONLY if args.analytics_only
        else RefreshMode.SAMPLE if args.sample
        else RefreshMode.FULL
    )
    failed: list[str] = []
    with RefreshRecorder() as recorder:
        recorder.start_run(mode, steps_total=len(steps) + 2)
        for position, (chain, extract) in enumerate(steps, start=1):
            LOGGER.info(STEP_LOG, chain.value, extract.value)
            step = recorder.start_step(position, chain.value, extract.value)
            try:
                run_step(chain, extract, args.sample, step, args.files_per_batch)
            except Exception as error:  # one chain's failure must not stop the others
                LOGGER.exception(STEP_FAILED_LOG, chain.value, extract.value)
                failed.append(f"{chain.value}/{extract.value}")
                step.finish(error)
            else:
                step.finish()
        analytics = recorder.start_step(len(steps) + 1, *ANALYTICS_STEP)
        try:
            refresh_analytics()
        except Exception as error:
            analytics.finish(error)
            recorder.finish_run(failed + ["analytics"])
            raise
        analytics.finish()
        categories = recorder.start_step(len(steps) + 2, *CATEGORIES_STEP)
        try:
            classify_new_products()
        # Prices are loaded either way; a missing model only leaves new products unclassified.
        except Exception as error:  # noqa: BLE001 - reported as this step's failure
            LOGGER.error(CATEGORIES_FAILED_LOG, error)
            failed.append("categories")
            categories.finish(error)
        else:
            categories.finish()
        recorder.finish_run(failed)
    if failed:
        LOGGER.error(SUMMARY_LOG, len(failed), ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
