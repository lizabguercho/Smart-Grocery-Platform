"""Extractor for Hatzi Hinam's price page (its online shop)."""

from src.data_extraction.chain_sources import HATZI_HINAM_SOURCE
from src.data_extraction.data_extraction_config import (
    PRICE_PAGE_PRICES_TYPE,
    PRICE_PAGE_PROMOS_TYPE,
    PRICE_PAGE_STORES_TYPE,
)
from src.data_extraction.pricepage.site import PricePageSite
from src.data_extraction.source_extractor import NamedFilesExtractor
from src.etl.enums import ExtractType

PRICE_PAGE_FILE_TYPES = {
    ExtractType.PRICES_FULL: PRICE_PAGE_PRICES_TYPE,
    ExtractType.STORES: PRICE_PAGE_STORES_TYPE,
    ExtractType.PROMO_FULL: PRICE_PAGE_PROMOS_TYPE,
}


class PricePageExtractor(NamedFilesExtractor):
    """Lists the shop's price page per file type and date."""

    def connect(self, extract_type: ExtractType) -> PricePageSite:
        return PricePageSite(self.source.site_url, PRICE_PAGE_FILE_TYPES[extract_type])


class HatziHinamExtractor(PricePageExtractor):
    source = HATZI_HINAM_SOURCE
