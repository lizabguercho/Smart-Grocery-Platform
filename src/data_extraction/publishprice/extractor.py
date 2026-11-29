"""Extractor for Carrefour's own price site (a PublishPrice page)."""

from src.data_extraction.chain_sources import CARREFOUR_SOURCE
from src.data_extraction.publishprice.site import PublishPriceSite
from src.data_extraction.source_extractor import NamedFilesExtractor
from src.etl.enums import ExtractType


class PublishPriceExtractor(NamedFilesExtractor):
    """Lists today's folder on the chain's price site; one listing serves every file type."""

    # The page shows today's folder only: no files yet means not published yet.
    requires_files = True

    def connect(self, extract_type: ExtractType) -> PublishPriceSite:
        return PublishPriceSite(self.source.site_url)


class CarrefourExtractor(PublishPriceExtractor):
    source = CARREFOUR_SOURCE
