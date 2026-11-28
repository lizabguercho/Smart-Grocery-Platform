"""Extractor base for chains on a shared download platform (Cerberus, laibcatalog).

The platform subclass says how to download; the chain subclass names its
`ChainSource`. Without download, the chain's local raw-data folders are used.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

from src.data_extraction.chain_extractor import ChainExtractor
from src.data_extraction.chain_sources import ChainSource
from src.data_extraction.data_extraction_config import (
    PRICE_FULL_FILE_LABEL,
    PROMO_FULL_FILE_LABEL,
    STORES_FILE_LABEL,
)
from src.data_extraction.local_files import (
    list_local_price_full_files,
    list_local_promo_full_files,
    list_local_stores_files,
    require_local_files,
)
from src.data_extraction.snapshots import parse_promo_full_filename
from src.etl.constants import (
    FOUND_LOCAL_FILES_MESSAGE,
    SKIPPING_DOWNLOAD_MESSAGE,
    USING_FILES_MESSAGE,
)
from src.etl.enums import ExtractType
from src.etl.options import PipelineOptions


class SourceExtractor(ChainExtractor):
    """Downloads or locates one chain's files on a shared platform.

    Args:
        source: Overrides the class's `source` (tests point it at temporary folders).
    """

    source: ClassVar[ChainSource]

    def __init__(
        self,
        extract_type: ExtractType,
        options: PipelineOptions,
        source: ChainSource | None = None,
    ) -> None:
        super().__init__(extract_type, options)
        if source is not None:
            self.source = source  # type: ignore[misc]  # instance override of the class default

    @abstractmethod
    def download_price_full(self) -> list[Path]:
        """Download the chain's latest PriceFull files."""

    @abstractmethod
    def download_stores(self) -> list[Path]:
        """Download the chain's latest Stores files."""

    @abstractmethod
    def download_promo_full(self) -> list[Path]:
        """Download the chain's latest PromoFull files."""

    def extract_price_full(self) -> list[Path]:
        return self._extract(
            self.download_price_full,
            lambda: list_local_price_full_files(self.source.price_full_dir),
            self.source.price_full_dir,
            PRICE_FULL_FILE_LABEL,
        )

    def extract_stores(self) -> list[Path]:
        return self._extract(
            self.download_stores,
            lambda: list_local_stores_files(self.source.stores_dir),
            self.source.stores_dir,
            STORES_FILE_LABEL,
        )

    def extract_promo_full(self) -> list[Path]:
        return self._extract(
            self.download_promo_full,
            lambda: [
                path
                for path in list_local_promo_full_files(self.source.promo_full_dir)
                if not self._is_skipped_promo_file(path.name)
            ],
            self.source.promo_full_dir,
            PROMO_FULL_FILE_LABEL,
        )

    def _is_skipped_promo_file(self, name: str) -> bool:
        parsed = parse_promo_full_filename(name)
        return parsed is not None and self.source.skips_promo_store(parsed[0])

    def _extract(
        self,
        download: Callable[[], list[Path]],
        list_local: Callable[[], list[Path]],
        raw_dir: Path,
        file_label: str,
    ) -> list[Path]:
        if self.options.download:
            downloaded_files = download()
            print(USING_FILES_MESSAGE.format(count=len(downloaded_files)), flush=True)
            return downloaded_files

        print(SKIPPING_DOWNLOAD_MESSAGE, flush=True)
        local_files = list_local()
        print(FOUND_LOCAL_FILES_MESSAGE.format(count=len(local_files)), flush=True)
        return require_local_files(local_files, raw_dir, file_label=file_label)
