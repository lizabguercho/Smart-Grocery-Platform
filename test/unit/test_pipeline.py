from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from src.etl.pipeline import Pipeline, PipelineBatchError
from src.etl.protocols import Extractor, Loader, Parser


class FakeExtractor(Extractor):
    def __init__(self, files: list[Path], error: Exception | None = None) -> None:
        self.files = files
        self.error = error
        self.calls = 0

    def extract(self) -> list[Path]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.files


class FakeParser(Parser[str]):
    def __init__(
        self,
        records: Sequence[str],
        error: Exception | None = None,
    ) -> None:
        self.records = records
        self.error = error
        self.calls: list[list[Path]] = []

    def parse(self, files: list[Path]) -> Sequence[str]:
        self.calls.append(files)
        if self.error is not None:
            raise self.error
        return self.records


class FakeLoader(Loader[str]):
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[Sequence[str]] = []

    def load(self, records: Sequence[str]) -> None:
        self.calls.append(records)
        if self.error is not None:
            raise self.error


def test_pipeline_runs_extract_then_parse_then_load() -> None:
    files = [Path("a.gz"), Path("b.gz")]
    extractor = FakeExtractor(files)
    parser = FakeParser(["record-1", "record-2"])
    loader = FakeLoader()
    pipeline = Pipeline(extractor, parser, loader)

    result = pipeline.run()

    assert extractor.calls == 1
    assert parser.calls == [files]
    assert loader.calls == [["record-1", "record-2"]]
    assert (result.files, result.records, result.batches) == (2, 2, 1)


def test_pipeline_does_not_parse_when_extract_fails() -> None:
    extractor = FakeExtractor([], error=RuntimeError("extract failed"))
    parser = FakeParser(["unused"])
    loader = FakeLoader()
    pipeline = Pipeline(extractor, parser, loader)

    with pytest.raises(RuntimeError, match="extract failed"):
        pipeline.run()

    assert parser.calls == []
    assert loader.calls == []


def test_pipeline_does_not_load_when_parse_fails() -> None:
    files = [Path("a.gz")]
    extractor = FakeExtractor(files)
    parser = FakeParser([], error=ValueError("parse failed"))
    loader = FakeLoader()
    pipeline = Pipeline(extractor, parser, loader)

    with pytest.raises(PipelineBatchError, match="parse failed"):
        pipeline.run()

    assert parser.calls == [files]
    assert loader.calls == []


class PerFileParser(Parser[str]):
    """One record per file; fails on files named in `failing`."""

    def __init__(self, failing: set[str] | None = None) -> None:
        self.failing = failing or set()
        self.calls: list[list[Path]] = []

    def parse(self, files: list[Path]) -> Sequence[str]:
        self.calls.append(files)
        bad = [file.name for file in files if file.name in self.failing]
        if bad:
            raise ValueError(f"cannot parse {bad[0]}")
        return [file.stem for file in files]


def numbered_files(count: int) -> list[Path]:
    return [Path(f"store-{index:03d}.gz") for index in range(count)]


def test_pipeline_parses_and_loads_one_batch_at_a_time() -> None:
    files = numbered_files(25)
    parser = PerFileParser()
    loader = FakeLoader()

    result = Pipeline(FakeExtractor(files), parser, loader, files_per_batch=10).run()

    assert [len(batch) for batch in parser.calls] == [10, 10, 5]
    assert [batch for batch in parser.calls] == [files[:10], files[10:20], files[20:]]
    assert [len(records) for records in loader.calls] == [10, 10, 5]
    assert (result.files, result.records, result.batches, result.failed) == (25, 25, 3, ())


def test_a_failed_batch_does_not_stop_the_others() -> None:
    files = numbered_files(6)
    loader = FakeLoader()
    pipeline = Pipeline(
        FakeExtractor(files), PerFileParser(failing={"store-003.gz"}), loader, files_per_batch=2
    )

    with pytest.raises(PipelineBatchError) as raised:
        pipeline.run()

    assert [list(records) for records in loader.calls] == [
        ["store-000", "store-001"], ["store-004", "store-005"],
    ]
    result = raised.value.result
    assert (result.records, result.batches) == (4, 3)
    assert [batch.index for batch in result.failed] == [2]
    assert "store-002.gz .. store-003.gz" in str(raised.value)


def test_a_failed_load_is_reported_like_a_failed_parse() -> None:
    pipeline = Pipeline(
        FakeExtractor(numbered_files(2)), PerFileParser(), FakeLoader(error=RuntimeError("db down"))
    )

    with pytest.raises(PipelineBatchError, match="db down"):
        pipeline.run()


def test_no_files_means_no_parse_and_no_load() -> None:
    parser = PerFileParser()
    loader = FakeLoader()

    result = Pipeline(FakeExtractor([]), parser, loader).run()

    assert parser.calls == [] and loader.calls == []
    assert result.batches == 0


def test_batch_size_must_be_positive() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        Pipeline(FakeExtractor([]), PerFileParser(), FakeLoader(), files_per_batch=0)
