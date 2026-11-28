"""Extract once, then parse and load the files in batches.

Parsing every file of a chain into one list made memory grow with the number of
stores (Shufersal: ~2.7 million rows, ~4 GB of objects plus their database tuples
while loading, 5-6 GB in all). Each batch is parsed, loaded
and released before the next, so memory stays bounded by `files_per_batch`.

The loaders are upserts keyed by chain, store, item and date, so loading in
batches gives the same result as one large load. A failed batch is reported
and the remaining batches still load; `run` then raises `PipelineBatchError`
naming the failed batches, so callers still see the failure.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Generic

from src.etl.constants import (
    BATCH_FAILED_MESSAGE,
    BATCH_MESSAGE,
    DEFAULT_FILES_PER_BATCH,
    EXTRACT_STEP_MESSAGE,
    EXTRACTED_FILES_MESSAGE,
    INVALID_BATCH_SIZE_MESSAGE,
    LOAD_STEP_MESSAGE,
    PARSE_STEP_MESSAGE,
    PARSED_RECORDS_MESSAGE,
    PIPELINE_DONE_MESSAGE,
    PIPELINE_FAILED_MESSAGE,
)
from src.etl.protocols import Extractor, Loader, Parser, PipelineObserver, T


@dataclass(frozen=True)
class FailedBatch:
    """One batch that could not be parsed or loaded."""

    index: int
    files: tuple[Path, ...]
    error: Exception


@dataclass(frozen=True)
class PipelineResult:
    """What a run loaded."""

    files: int
    records: int
    batches: int
    failed: tuple[FailedBatch, ...] = ()


class PipelineBatchError(RuntimeError):
    """Some batches failed; the others were loaded."""

    def __init__(self, result: PipelineResult) -> None:
        details = "; ".join(
            f"batch {batch.index} ({batch.files[0].name} .. {batch.files[-1].name}): "
            f"{type(batch.error).__name__}: {batch.error}"
            for batch in result.failed
        )
        super().__init__(
            PIPELINE_FAILED_MESSAGE.format(
                failed=len(result.failed), batches=result.batches, details=details
            )
        )
        self.result = result


class Pipeline(Generic[T]):
    def __init__(
        self,
        extractor: Extractor,
        parser: Parser[T],
        loader: Loader[T],
        files_per_batch: int = DEFAULT_FILES_PER_BATCH,
        observer: PipelineObserver | None = None,
    ) -> None:
        if files_per_batch < 1:
            raise ValueError(INVALID_BATCH_SIZE_MESSAGE.format(value=files_per_batch))
        self.extractor = extractor
        self.parser = parser
        self.loader = loader
        self.files_per_batch = files_per_batch
        self.observer = observer or PipelineObserver()

    def run(self) -> PipelineResult:
        """Extract, then parse and load batch by batch.

        Raises:
            Exception: Whatever the extractor raises (nothing is parsed then).
            PipelineBatchError: If any batch failed, after every batch was tried.
        """

        print(EXTRACT_STEP_MESSAGE, flush=True)
        files = self.extractor.extract()
        print(EXTRACTED_FILES_MESSAGE.format(count=len(files)), flush=True)

        batches = [
            files[start : start + self.files_per_batch]
            for start in range(0, len(files), self.files_per_batch)
        ]
        self.observer.extracted(files, len(batches))
        loaded = 0
        failed: list[FailedBatch] = []
        for index, batch in enumerate(batches, start=1):
            print(
                BATCH_MESSAGE.format(
                    index=index,
                    total=len(batches),
                    count=len(batch),
                    first=batch[0].name,
                    last=batch[-1].name,
                ),
                flush=True,
            )
            self.observer.batch_started(index, batch)
            try:
                rows = self._parse_and_load(batch)
            except Exception as error:  # noqa: BLE001 - any batch failure is reported, then the rest load
                print(
                    BATCH_FAILED_MESSAGE.format(
                        index=index,
                        total=len(batches),
                        error_type=type(error).__name__,
                        error=error,
                    ),
                    flush=True,
                )
                failed.append(FailedBatch(index=index, files=tuple(batch), error=error))
                self.observer.batch_failed(index, error)
                continue
            loaded += rows
            self.observer.batch_succeeded(index, rows)

        result = PipelineResult(
            files=len(files), records=loaded, batches=len(batches), failed=tuple(failed)
        )
        print(
            PIPELINE_DONE_MESSAGE.format(
                records=loaded, files=len(files), batches=len(batches)
            ),
            flush=True,
        )
        if failed:
            raise PipelineBatchError(result)
        return result

    def _parse_and_load(self, files: list[Path]) -> int:
        print(PARSE_STEP_MESSAGE, flush=True)
        records = self.parser.parse(files)
        count = len(records)
        print(PARSED_RECORDS_MESSAGE.format(count=count), flush=True)

        print(LOAD_STEP_MESSAGE, flush=True)
        self.loader.load(records)
        return count
