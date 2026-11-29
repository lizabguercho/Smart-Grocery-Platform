from pathlib import Path

import pytest

from src.data_extraction.chain_sources import (
    CARREFOUR_SOURCE,
    HATZI_HINAM_SOURCE,
    KESHET_TEAMIM_SOURCE,
    MAHSANEI_HASHUK_SOURCE,
    OSHER_AD_SOURCE,
    RAMI_LEVY_SOURCE,
    SUPER_BAREKET_SOURCE,
    TIV_TAAM_SOURCE,
    VICTORY_SOURCE,
    YOCHANANOF_SOURCE,
    ChainSource,
)
from src.data_extraction.data_extraction_config import (
    SHUFERSAL_PRICE_FULL_RAW_DATA_DIR,
    SHUFERSAL_PROMO_FULL_RAW_DATA_DIR,
    SHUFERSAL_STORES_RAW_DATA_DIR,
)

SOURCES = (
    RAMI_LEVY_SOURCE,
    VICTORY_SOURCE,
    YOCHANANOF_SOURCE,
    OSHER_AD_SOURCE,
    TIV_TAAM_SOURCE,
    KESHET_TEAMIM_SOURCE,
    MAHSANEI_HASHUK_SOURCE,
    CARREFOUR_SOURCE,
    SUPER_BAREKET_SOURCE,
    HATZI_HINAM_SOURCE,
)


def test_shufersal_raw_directories_use_chain_subfolders() -> None:
    assert SHUFERSAL_PRICE_FULL_RAW_DATA_DIR == Path("data/raw/price_full/shufersal")
    assert SHUFERSAL_STORES_RAW_DATA_DIR == Path("data/raw/stores/shufersal")
    assert SHUFERSAL_PROMO_FULL_RAW_DATA_DIR == Path("data/raw/promo_full/shufersal")


def test_existing_chains_keep_their_raw_directories() -> None:
    assert RAMI_LEVY_SOURCE.price_full_dir == Path("data/raw/price_full/rami_levy")
    assert RAMI_LEVY_SOURCE.stores_dir == Path("data/raw/stores/rami_levy")
    assert RAMI_LEVY_SOURCE.promo_full_dir == Path("data/raw/promo_full/rami_levy")
    assert VICTORY_SOURCE.price_full_dir == Path("data/raw/price_full/victory")
    assert VICTORY_SOURCE.stores_dir == Path("data/raw/stores/victory")
    assert VICTORY_SOURCE.promo_full_dir == Path("data/raw/promo_full/victory")


@pytest.mark.parametrize("source", SOURCES, ids=lambda source: source.chain.value)
def test_every_source_has_its_own_folders(source: ChainSource) -> None:
    name = source.chain.value
    assert source.price_full_dir == Path("data/raw/price_full") / name
    assert source.stores_dir == Path("data/raw/stores") / name
    assert source.promo_full_dir == Path("data/raw/promo_full") / name


def test_sources_have_distinct_chain_ids() -> None:
    assert len({source.chain_id for source in SOURCES}) == len(SOURCES)


def test_cerberus_sources_carry_the_public_portal_usernames() -> None:
    assert RAMI_LEVY_SOURCE.portal_username == "RamiLevi"
    assert YOCHANANOF_SOURCE.portal_username == "yohananof"
    assert OSHER_AD_SOURCE.portal_username == "osherad"
    assert TIV_TAAM_SOURCE.portal_username == "TivTaam"
    assert KESHET_TEAMIM_SOURCE.portal_username == "Keshet"


def test_only_rami_levy_skips_promo_store_039() -> None:
    assert RAMI_LEVY_SOURCE.skips_promo_store("039")
    assert RAMI_LEVY_SOURCE.skips_promo_store("39")
    assert not RAMI_LEVY_SOURCE.skips_promo_store("001")
    assert not YOCHANANOF_SOURCE.skips_promo_store("039")
