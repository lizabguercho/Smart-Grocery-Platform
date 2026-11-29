"""Where each chain publishes, for the download platforms shared by several chains.

Cerberus (the published-prices portal), laibcatalog and Bina Projects serve
several chains each, and Carrefour's price site uses a page layout other
chains use too. Only the chain's identity changes: its chain id, the public
portal username (Cerberus), the site address (Carrefour, Bina) and the
raw-data folders. A `ChainSource` holds those, so one downloader per platform
serves every chain on it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.data_extraction.data_extraction_config import (
    CARREFOUR_CHAIN_ID,
    CARREFOUR_PRICES_URL,
    HATZI_HINAM_CHAIN_ID,
    HATZI_HINAM_PRICES_URL,
    KESHET_TEAMIM_CHAIN_ID,
    KESHET_TEAMIM_PORTAL_USERNAME,
    MAHSANEI_HASHUK_CHAIN_ID,
    OSHER_AD_CHAIN_ID,
    OSHER_AD_PORTAL_USERNAME,
    PRICE_FULL_RAW_DATA_DIR,
    PROMO_FULL_RAW_BASE_DIR,
    RAMI_LEVY_CHAIN_ID,
    RAMI_LEVY_PORTAL_USERNAME,
    RAMI_LEVY_UNSUPPORTED_STORE_ID,
    STORES_RAW_BASE_DIR,
    SUPER_BAREKET_BINA_URL,
    SUPER_BAREKET_CHAIN_ID,
    TIV_TAAM_CHAIN_ID,
    TIV_TAAM_PORTAL_USERNAME,
    VICTORY_CHAIN_ID,
    YOCHANANOF_CHAIN_ID,
    YOCHANANOF_PORTAL_USERNAME,
)
from src.etl.enums import Chain


@dataclass(frozen=True)
class ChainSource:
    """One chain on a shared download platform.

    Attributes:
        chain: The chain.
        chain_id: Its GS1 chain id, the prefix of every file it publishes
            (and laibcatalog's `edi` parameter).
        portal_username: Public Cerberus portal account; empty elsewhere.
        site_url: The chain's own price site (Carrefour, Hatzi Hinam) or Bina
            sub-domain.
        price_full_dir / stores_dir / promo_full_dir: Raw-data folders.
        skipped_promo_store_ids: Stores whose PromoFull files are skipped
            (Rami Levy's store 039 publishes an incompatible format).
    """

    chain: Chain
    chain_id: str
    price_full_dir: Path
    stores_dir: Path
    promo_full_dir: Path
    portal_username: str = ""
    site_url: str = ""
    skipped_promo_store_ids: frozenset[str] = field(default_factory=frozenset)

    def skips_promo_store(self, store_id: str) -> bool:
        wanted = store_id.strip().lstrip("0")
        return any(wanted == skipped.lstrip("0") for skipped in self.skipped_promo_store_ids)


def chain_source(
    chain: Chain,
    chain_id: str,
    *,
    portal_username: str = "",
    site_url: str = "",
    skipped_promo_store_ids: frozenset[str] = frozenset(),
) -> ChainSource:
    """Build a source whose raw-data folders are named after the chain."""

    return ChainSource(
        chain=chain,
        chain_id=chain_id,
        price_full_dir=PRICE_FULL_RAW_DATA_DIR / chain.value,
        stores_dir=STORES_RAW_BASE_DIR / chain.value,
        promo_full_dir=PROMO_FULL_RAW_BASE_DIR / chain.value,
        portal_username=portal_username,
        site_url=site_url,
        skipped_promo_store_ids=skipped_promo_store_ids,
    )


# Cerberus published-prices portal.
RAMI_LEVY_SOURCE = chain_source(
    Chain.RAMI_LEVY,
    RAMI_LEVY_CHAIN_ID,
    portal_username=RAMI_LEVY_PORTAL_USERNAME,
    skipped_promo_store_ids=frozenset({RAMI_LEVY_UNSUPPORTED_STORE_ID}),
)
YOCHANANOF_SOURCE = chain_source(
    Chain.YOCHANANOF, YOCHANANOF_CHAIN_ID, portal_username=YOCHANANOF_PORTAL_USERNAME
)
OSHER_AD_SOURCE = chain_source(
    Chain.OSHER_AD, OSHER_AD_CHAIN_ID, portal_username=OSHER_AD_PORTAL_USERNAME
)
TIV_TAAM_SOURCE = chain_source(
    Chain.TIV_TAAM, TIV_TAAM_CHAIN_ID, portal_username=TIV_TAAM_PORTAL_USERNAME
)
KESHET_TEAMIM_SOURCE = chain_source(
    Chain.KESHET_TEAMIM,
    KESHET_TEAMIM_CHAIN_ID,
    portal_username=KESHET_TEAMIM_PORTAL_USERNAME,
)

# laibcatalog (Matrix).
VICTORY_SOURCE = chain_source(Chain.VICTORY, VICTORY_CHAIN_ID)
MAHSANEI_HASHUK_SOURCE = chain_source(Chain.MAHSANEI_HASHUK, MAHSANEI_HASHUK_CHAIN_ID)

# Carrefour's own price site.
CARREFOUR_SOURCE = chain_source(
    Chain.CARREFOUR, CARREFOUR_CHAIN_ID, site_url=CARREFOUR_PRICES_URL
)

# Bina Projects.
SUPER_BAREKET_SOURCE = chain_source(
    Chain.SUPER_BAREKET, SUPER_BAREKET_CHAIN_ID, site_url=SUPER_BAREKET_BINA_URL
)

# Hatzi Hinam's online shop price page.
HATZI_HINAM_SOURCE = chain_source(
    Chain.HATZI_HINAM, HATZI_HINAM_CHAIN_ID, site_url=HATZI_HINAM_PRICES_URL
)
