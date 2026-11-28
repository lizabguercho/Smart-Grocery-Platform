"""Tests for ETL progress recording (fake connection) and the pipeline observer."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from unittest.mock import MagicMock

from src.database_loader.progress import RefreshRecorder
from src.etl.pipeline import Pipeline, PipelineBatchError
from src.etl.protocols import Extractor, Loader, Parser, PipelineObserver


class FakeConnection:
    """Records every statement; INSERT ... RETURNING answers ids 1, 2, 3..."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.statements: list[tuple[str, tuple]] = []
        self.next_id = 0
        self.closed = False

    def execute(self, sql: str, params: tuple = ()):
        if self.fail:
            raise RuntimeError("database gone")
        self.statements.append((" ".join(sql.split()), params))
        self.next_id += 1
        result = MagicMock()
        result.fetchone.return_value = (self.next_id,)
        return result

    def close(self) -> None:
        self.closed = True

    def sql_starting(self, prefix: str) -> list[tuple]:
        return [params for sql, params in self.statements if sql.startswith(prefix)]


FILES = [Path(f"PriceFull-{index:03d}.gz") for index in range(3)]


def test_a_run_records_steps_batches_and_totals() -> None:
    connection = FakeConnection()
    with RefreshRecorder(connect=lambda: connection) as recorder:
        recorder.start_run("sample", steps_total=2)
        step = recorder.start_step(1, "shufersal", "prices_full")
        step.extracted(FILES, batches=2)
        step.batch_started(1, FILES[:2])
        step.batch_succeeded(1, rows=1200)
        step.batch_started(2, FILES[2:])
        step.batch_failed(2, ValueError("bad xml"))
        step.finish(PipelineBatchError.__new__(PipelineBatchError))
        recorder.finish_run(["shufersal/prices_full"])

    assert connection.sql_starting("INSERT INTO grocery.etl_runs") == [("sample", 2)]
    run_id = 1
    assert connection.sql_starting("INSERT INTO grocery.etl_steps") == [
        (run_id, 1, "shufersal", "prices_full")
    ]
    step_id = 2
    assert connection.sql_starting("UPDATE grocery.etl_steps SET extracted_at") == [
        (3, 2, step_id)
    ]
    assert connection.sql_starting("INSERT INTO grocery.etl_batches") == [
        (step_id, 1, 2, "PriceFull-000.gz", "PriceFull-001.gz"),
        (step_id, 2, 1, "PriceFull-002.gz", "PriceFull-002.gz"),
    ]
    finished = connection.sql_starting("WITH sizes AS")
    assert finished[0] == ("succeeded", 1200, None, step_id, 1)
    assert finished[1][0] == "failed" and "bad xml" in finished[1][2]
    assert connection.sql_starting("UPDATE grocery.etl_steps SET rows_loaded") == [
        (1200, step_id)
    ]
    run_status = connection.sql_starting("UPDATE grocery.etl_runs")
    assert run_status == [("failed", "shufersal/prices_full", run_id)]
    assert connection.closed


def test_a_successful_run_is_marked_succeeded() -> None:
    connection = FakeConnection()
    with RefreshRecorder(connect=lambda: connection) as recorder:
        recorder.start_run("full", steps_total=1)
        recorder.finish_run([])

    assert connection.sql_starting("UPDATE grocery.etl_runs") == [("succeeded", None, 1)]


def test_monitoring_failures_never_stop_the_refresh() -> None:
    def unreachable():
        raise ConnectionError("no database")

    with RefreshRecorder(connect=unreachable) as recorder:
        recorder.start_run("full", steps_total=1)
        step = recorder.start_step(1, "victory", "stores")
        step.extracted(FILES, batches=1)
        step.batch_succeeded(1, rows=5)
        step.finish()
        recorder.finish_run([])

    broken = FakeConnection(fail=True)
    with RefreshRecorder(connect=lambda: broken) as recorder:
        recorder.start_run("full", steps_total=1)
        recorder.start_step(1, "victory", "stores").batch_succeeded(1, rows=5)


class ListExtractor(Extractor):
    def extract(self) -> list[Path]:
        return FILES


class NameParser(Parser[str]):
    def parse(self, files: list[Path]) -> Sequence[str]:
        if any("002" in file.name for file in files):
            raise ValueError("bad file")
        return [file.name for file in files]


class NullLoader(Loader[str]):
    def load(self, records: Sequence[str]) -> None:
        pass


class EventLog(PipelineObserver):
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def extracted(self, files, batches):
        self.events.append(("extracted", len(files), batches))

    def batch_started(self, index, files):
        self.events.append(("started", index, len(files)))

    def batch_succeeded(self, index, rows):
        self.events.append(("succeeded", index, rows))

    def batch_failed(self, index, error):
        self.events.append(("failed", index, str(error)))


def test_the_pipeline_tells_its_observer_about_every_batch() -> None:
    log = EventLog()
    pipeline = Pipeline(ListExtractor(), NameParser(), NullLoader(), files_per_batch=2, observer=log)

    try:
        pipeline.run()
    except PipelineBatchError:
        pass

    assert log.events == [
        ("extracted", 3, 2),
        ("started", 1, 2),
        ("succeeded", 1, 2),
        ("started", 2, 1),
        ("failed", 2, "bad file"),
    ]
