"""Record a data refresh in grocery.etl_runs / etl_steps / etl_batches.

The web app's Admin page reads these tables to show progress, an ETA, the
curve of rows added and any errors, while the refresh runs.

Monitoring must never stop a load: every write is wrapped, and a failure only
logs a warning (the refresh carries on, just less visible).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, Self

from src.database_loader.connection import get_connection
from src.etl.protocols import PipelineObserver

LOGGER = logging.getLogger(__name__)

RECORDING_FAILED_LOG = "Could not record ETL progress (%s); the refresh continues."
MAX_ERROR_LENGTH = 2000

START_RUN_SQL = """
INSERT INTO grocery.etl_runs (mode, steps_total) VALUES (%s, %s) RETURNING run_id
"""
FINISH_RUN_SQL = """
UPDATE grocery.etl_runs SET finished_at = now(), status = %s, error = %s WHERE run_id = %s
"""
START_STEP_SQL = """
INSERT INTO grocery.etl_steps (run_id, position, chain, extract_type)
VALUES (%s, %s, %s, %s) RETURNING step_id
"""
STEP_EXTRACTED_SQL = """
UPDATE grocery.etl_steps
SET extracted_at = now(), status = 'loading', files = %s, batches_total = %s
WHERE step_id = %s
"""
FINISH_STEP_SQL = """
UPDATE grocery.etl_steps SET finished_at = now(), status = %s, error = %s WHERE step_id = %s
"""
START_BATCH_SQL = """
INSERT INTO grocery.etl_batches (step_id, batch_index, files, first_file, last_file)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (step_id, batch_index) DO NOTHING
"""
# Live row counts from the statistics collector: instant, unlike COUNT(*) on millions of rows.
FINISH_BATCH_SQL = """
WITH sizes AS (
    SELECT
        MAX(n_live_tup) FILTER (WHERE relname = 'products') AS products_total,
        MAX(n_live_tup) FILTER (WHERE relname = 'product_prices') AS prices_total
    FROM pg_stat_user_tables
    WHERE schemaname = 'grocery'
)
UPDATE grocery.etl_batches AS b
SET finished_at = now(), status = %s, rows_parsed = %s, error = %s,
    products_total = sizes.products_total, prices_total = sizes.prices_total
FROM sizes
WHERE b.step_id = %s AND b.batch_index = %s
"""
ADD_STEP_ROWS_SQL = """
UPDATE grocery.etl_steps SET rows_loaded = rows_loaded + %s WHERE step_id = %s
"""


class RunStatus:
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


def _short(error: BaseException | str | None) -> str | None:
    if error is None:
        return None
    text = error if isinstance(error, str) else f"{type(error).__name__}: {error}"
    return text[:MAX_ERROR_LENGTH]


class RefreshRecorder:
    """Records one refresh run. Use as a context manager (one connection, autocommit).

    Args:
        connect: Opens the database connection; tests pass a fake.
    """

    def __init__(self, connect: Callable[[], Any] = get_connection) -> None:
        self._connect = connect
        self._connection = None
        self.run_id: int | None = None

    def __enter__(self) -> Self:
        try:
            self._connection = self._connect()
            self._connection.autocommit = True
        except Exception as error:  # noqa: BLE001 - monitoring must not stop the refresh
            LOGGER.warning(RECORDING_FAILED_LOG, error)
            self._connection = None
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._connection is not None:
            self._connection.close()

    def start_run(self, mode: str, steps_total: int) -> None:
        row = self._fetch_one(START_RUN_SQL, (mode, steps_total))
        self.run_id = row[0] if row else None

    def finish_run(self, failed_steps: list[str]) -> None:
        if self.run_id is None:
            return
        status = RunStatus.FAILED if failed_steps else RunStatus.SUCCEEDED
        error = ", ".join(failed_steps) if failed_steps else None
        self._execute(FINISH_RUN_SQL, (status, _short(error), self.run_id))

    def start_step(self, position: int, chain: str, extract_type: str) -> StepRecorder:
        step_id = None
        if self.run_id is not None:
            row = self._fetch_one(START_STEP_SQL, (self.run_id, position, chain, extract_type))
            step_id = row[0] if row else None
        return StepRecorder(self, step_id)

    def _fetch_one(self, sql: str, params: tuple) -> tuple | None:
        if self._connection is None:
            return None
        try:
            return self._connection.execute(sql, params).fetchone()
        except Exception as error:  # noqa: BLE001 - monitoring must not stop the refresh
            LOGGER.warning(RECORDING_FAILED_LOG, error)
            return None

    def _execute(self, sql: str, params: tuple) -> None:
        if self._connection is None:
            return
        try:
            self._connection.execute(sql, params)
        except Exception as error:  # noqa: BLE001 - monitoring must not stop the refresh
            LOGGER.warning(RECORDING_FAILED_LOG, error)


class StepRecorder(PipelineObserver):
    """Records one step (chain + dataset) and its batches, as the pipeline's observer."""

    def __init__(self, run: RefreshRecorder, step_id: int | None) -> None:
        self._run = run
        self.step_id = step_id

    def extracted(self, files: list[Path], batches: int) -> None:
        self._write(STEP_EXTRACTED_SQL, (len(files), batches, self.step_id))

    def batch_started(self, index: int, files: list[Path]) -> None:
        self._write(
            START_BATCH_SQL,
            (self.step_id, index, len(files), files[0].name, files[-1].name),
        )

    def batch_succeeded(self, index: int, rows: int) -> None:
        self._write(
            FINISH_BATCH_SQL, (RunStatus.SUCCEEDED, rows, None, self.step_id, index)
        )
        self._write(ADD_STEP_ROWS_SQL, (rows, self.step_id))

    def batch_failed(self, index: int, error: Exception) -> None:
        self._write(
            FINISH_BATCH_SQL,
            (RunStatus.FAILED, None, _short(error), self.step_id, index),
        )

    def finish(self, error: BaseException | None = None) -> None:
        status = RunStatus.FAILED if error is not None else RunStatus.SUCCEEDED
        self._write(FINISH_STEP_SQL, (status, _short(error), self.step_id))

    def _write(self, sql: str, params: tuple) -> None:
        if self.step_id is not None:
            self._run._execute(sql, params)
