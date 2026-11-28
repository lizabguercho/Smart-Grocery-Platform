"""Extractors for the chains on the Cerberus published-prices portal."""

from pathlib import Path

from src.data_extraction.cerberus.download import (
    download_price_full_files,
    download_promo_full_files,
    download_store_files,
)
from src.data_extraction.chain_sources import (
    KESHET_TEAMIM_SOURCE,
    OSHER_AD_SOURCE,
    RAMI_LEVY_SOURCE,
    TIV_TAAM_SOURCE,
    YOCHANANOF_SOURCE,
)
from src.data_extraction.source_extractor import SourceExtractor


class CerberusExtractor(SourceExtractor):
    """Downloads through the portal with the chain's public account."""

    def download_price_full(self) -> list[Path]:
        return download_price_full_files(self.source, max_files=self.options.max_files)

    def download_stores(self) -> list[Path]:
        return download_store_files(self.source, max_files=self.options.max_files)

    def download_promo_full(self) -> list[Path]:
        return download_promo_full_files(self.source, max_files=self.options.max_files)


class RamiLevyExtractor(CerberusExtractor):
    source = RAMI_LEVY_SOURCE


class YochananofExtractor(CerberusExtractor):
    source = YOCHANANOF_SOURCE


class OsherAdExtractor(CerberusExtractor):
    source = OSHER_AD_SOURCE


class TivTaamExtractor(CerberusExtractor):
    source = TIV_TAAM_SOURCE


class KeshetTeamimExtractor(CerberusExtractor):
    source = KESHET_TEAMIM_SOURCE
