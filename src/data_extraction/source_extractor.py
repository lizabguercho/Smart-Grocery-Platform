"""Extractor bases for chains on a shared download platform.

The platform subclass says how to download; the chain subclass names its
`ChainSource`. Without download, the chain's local raw-data folders are used.
`NamedFilesExtractor` serves every platform that lists files by name
(Carrefour's price site, Bina Projects): the platform only says how to connect.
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
    SKIP_EXISTING_DOWNLOADS,
    STORES_FILE_LABEL,
)
from src.data_extraction.local_files import (
    list_local_price_full_files,
    list_local_promo_full_files,
    list_local_stores_files,
    require_local_files,
)
from src.data_extraction.named_files import (
    NamedFileClient,
    NameSelector,
    download_selected_files,
    select_latest_daily_promo_full_snapshot_names,
    select_latest_daily_snapshot_names,
    select_latest_daily_store_snapshot_names,
)
from src.data_extraction.snapshots import parse_promo_full_filename
from src.etl.constants import (
    FOUND_LOCAL_FILES_MESSAGE,
    NO_FILES_PUBLISHED_MESSAGE,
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


class NoFilesPublishedError(RuntimeError):
    """A site that lists only today's files has none of the wanted type yet."""


class NamedFilesExtractor(SourceExtractor):
    """A chain on a platform that lists file names and downloads by name.

    `requires_files`: the site lists only today's files, so finding none means
    the chain has not published yet; the step fails visibly instead of
    loading nothing.
    """

    requires_files: ClassVar[bool] = False

    @abstractmethod
    def connect(self, extract_type: ExtractType) -> NamedFileClient:
        """Open a client listing the chain's files of this extract type."""

    def download_price_full(self) -> list[Path]:
        return self._download_named(
            ExtractType.PRICES_FULL,
            self.source.price_full_dir,
            select_latest_daily_snapshot_names,
            PRICE_FULL_FILE_LABEL,
        )

    def download_stores(self) -> list[Path]:
        return self._download_named(
            ExtractType.STORES,
            self.source.stores_dir,
            select_latest_daily_store_snapshot_names,
            STORES_FILE_LABEL,
        )

    def download_promo_full(self) -> list[Path]:
        return self._download_named(
            ExtractType.PROMO_FULL,
            self.source.promo_full_dir,
            select_latest_daily_promo_full_snapshot_names,
            PROMO_FULL_FILE_LABEL,
        )

    def _download_named(
        self,
        extract_type: ExtractType,
        output_dir: Path,
        select_names: NameSelector,
        file_label: str,
    ) -> list[Path]:
        files = download_selected_files(
            client=self.connect(extract_type),
            source=self.source,
            output_dir=output_dir,
            select_names=select_names,
            file_label=file_label,
            max_files=self.options.max_files,
            skip_existing=SKIP_EXISTING_DOWNLOADS,
        )
        if not files and self.requires_files:
            raise NoFilesPublishedError(
                NO_FILES_PUBLISHED_MESSAGE.format(
                    chain=self.source.chain.value, file_label=file_label
                )
            )
        return files
