"""Extractors for the chains on laibcatalog (Matrix)."""

from pathlib import Path

from src.data_extraction.chain_sources import MAHSANEI_HASHUK_SOURCE, VICTORY_SOURCE
from src.data_extraction.laibcatalog.download import (
    download_price_full_files,
    download_promo_full_files,
    download_store_files,
)
from src.data_extraction.source_extractor import SourceExtractor


class LaibcatalogExtractor(SourceExtractor):
    """Downloads through the laibcatalog API, chain chosen by its chain id."""

    def download_price_full(self) -> list[Path]:
        return download_price_full_files(self.source, max_files=self.options.max_files)

    def download_stores(self) -> list[Path]:
        return download_store_files(self.source, max_files=self.options.max_files)

    def download_promo_full(self) -> list[Path]:
        return download_promo_full_files(self.source, max_files=self.options.max_files)


class VictoryExtractor(LaibcatalogExtractor):
    source = VICTORY_SOURCE


class MahsaneiHashukExtractor(LaibcatalogExtractor):
    source = MAHSANEI_HASHUK_SOURCE
