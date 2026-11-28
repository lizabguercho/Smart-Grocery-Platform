from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path
from typing import Generic, TypeVar

T = TypeVar("T")


class Extractor(ABC):
    @abstractmethod
    def extract(self) -> list[Path]:
        """Return local paths to extracted source files."""


class Parser(ABC, Generic[T]):
    @abstractmethod
    def parse(self, files: list[Path]) -> Sequence[T]:
        """Turn extracted files into domain records."""


class Loader(ABC, Generic[T]):
    @abstractmethod
    def load(self, records: Sequence[T]) -> None:
        """Persist parsed records."""


class PipelineObserver:
    """Told what a pipeline run is doing; every method is a no-op by default.

    The pipeline stays unaware of where progress goes (the database, a log, a
    test). An observer must not raise: a monitoring failure must never stop a load.
    """

    def extracted(self, files: list[Path], batches: int) -> None:
        """Extraction finished: `files` will be loaded in `batches` batches."""

    def batch_started(self, index: int, files: list[Path]) -> None:
        """Batch `index` (1-based) starts parsing."""

    def batch_succeeded(self, index: int, rows: int) -> None:
        """Batch `index` was parsed and loaded: `rows` records."""

    def batch_failed(self, index: int, error: Exception) -> None:
        """Batch `index` failed; the next batch still runs."""
