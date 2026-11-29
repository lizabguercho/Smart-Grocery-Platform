"""The chains the app shows match the ETL's chains and the SQL seed."""

from __future__ import annotations

import re

import pytest

from src.agent_platform.grocery.chains import (
    CHAIN_PROFILES,
    profile_for,
    profile_for_chain_id,
)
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
)
from src.database_loader.migrate import SQL_DIRECTORY
from src.etl.enums import Chain

SEED_ROW = re.compile(r"\((\d{13}), '([a-z_]+)', '([^']+)', (\d+)\)")


def test_every_etl_chain_has_exactly_one_profile() -> None:
    assert [profile.chain for profile in CHAIN_PROFILES] == list(Chain)


def test_sql_seed_matches_the_profiles() -> None:
    seed = (SQL_DIRECTORY / "15_chains.sql").read_text(encoding="utf-8")

    rows = [
        (int(chain_id), slug, name, int(order))
        for chain_id, slug, name, order in SEED_ROW.findall(seed)
    ]

    assert rows == [
        (profile.chain_id, profile.slug, profile.display_name, order)
        for order, profile in enumerate(CHAIN_PROFILES, start=1)
    ]


@pytest.mark.parametrize(
    "source",
    [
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
    ],
    ids=lambda source: source.chain.value,
)
def test_profiles_use_the_extraction_chain_ids(source) -> None:
    assert profile_for(source.chain).chain_id == int(source.chain_id)


def test_lookup_by_chain_id() -> None:
    assert profile_for_chain_id(7290785400000).display_name == "Keshet Teamim"
    assert profile_for_chain_id(1) is None
