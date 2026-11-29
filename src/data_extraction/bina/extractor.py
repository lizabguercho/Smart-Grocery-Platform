"""Extractors for chains on Bina Projects."""

from src.data_extraction.bina.site import BinaSite
from src.data_extraction.chain_sources import SUPER_BAREKET_SOURCE
from src.data_extraction.data_extraction_config import (
    BINA_PRICE_FULL_FILE_TYPE,
    BINA_PROMO_FULL_FILE_TYPE,
    BINA_STORES_FILE_TYPE,
)
from src.data_extraction.source_extractor import NamedFilesExtractor
from src.etl.enums import ExtractType

BINA_FILE_TYPES = {
    ExtractType.PRICES_FULL: BINA_PRICE_FULL_FILE_TYPE,
    ExtractType.STORES: BINA_STORES_FILE_TYPE,
    ExtractType.PROMO_FULL: BINA_PROMO_FULL_FILE_TYPE,
}


class BinaExtractor(NamedFilesExtractor):
    """Lists the chain's Bina site per file type (the listing is capped at 1,000 rows)."""

    def connect(self, extract_type: ExtractType) -> BinaSite:
        return BinaSite(self.source.site_url, self.source.chain_id, BINA_FILE_TYPES[extract_type])


class SuperBareketExtractor(BinaExtractor):
    source = SUPER_BAREKET_SOURCE
