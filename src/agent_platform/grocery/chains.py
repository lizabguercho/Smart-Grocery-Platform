"""How the chains appear in the analytical tables, the tools and the web app.

Per-chain prices live in `grocery.chain_prices` (one row per product and
chain), so a chain is identified by its chain id in SQL, by a slug in the web
API and by a display label in prose. `CHAIN_PROFILES` holds all three, in
display order; `sql/15_chains.sql` seeds `grocery.chains` with the same rows.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.data_extraction.data_extraction_config import (
    CARREFOUR_CHAIN_ID,
    HATZI_HINAM_CHAIN_ID,
    KESHET_TEAMIM_CHAIN_ID,
    MAHSANEI_HASHUK_CHAIN_ID,
    OSHER_AD_CHAIN_ID,
    RAMI_LEVY_CHAIN_ID,
    SHUFERSAL_CHAIN_ID,
    SUPER_BAREKET_CHAIN_ID,
    TIV_TAAM_CHAIN_ID,
    VICTORY_CHAIN_ID,
    YOCHANANOF_CHAIN_ID,
)
from src.etl.enums import Chain


@dataclass(frozen=True)
class ChainProfile:
    """A chain's identity across the analytical layer."""

    chain: Chain
    chain_id: int
    display_name: str

    @property
    def slug(self) -> str:
        return self.chain.value


CHAIN_PROFILES: tuple[ChainProfile, ...] = (
    ChainProfile(Chain.SHUFERSAL, int(SHUFERSAL_CHAIN_ID), "Shufersal"),
    ChainProfile(Chain.RAMI_LEVY, int(RAMI_LEVY_CHAIN_ID), "Rami Levy"),
    ChainProfile(Chain.VICTORY, int(VICTORY_CHAIN_ID), "Victory"),
    ChainProfile(Chain.YOCHANANOF, int(YOCHANANOF_CHAIN_ID), "Yochananof"),
    ChainProfile(Chain.OSHER_AD, int(OSHER_AD_CHAIN_ID), "Osher Ad"),
    ChainProfile(Chain.TIV_TAAM, int(TIV_TAAM_CHAIN_ID), "Tiv Taam"),
    ChainProfile(Chain.KESHET_TEAMIM, int(KESHET_TEAMIM_CHAIN_ID), "Keshet Teamim"),
    ChainProfile(Chain.MAHSANEI_HASHUK, int(MAHSANEI_HASHUK_CHAIN_ID), "Mahsanei HaShuk"),
    ChainProfile(Chain.CARREFOUR, int(CARREFOUR_CHAIN_ID), "Carrefour"),
    ChainProfile(Chain.SUPER_BAREKET, int(SUPER_BAREKET_CHAIN_ID), "Super Bareket"),
    ChainProfile(Chain.HATZI_HINAM, int(HATZI_HINAM_CHAIN_ID), "Hatzi Hinam"),
)

CHAIN_COUNT = len(CHAIN_PROFILES)

_BY_CHAIN = {profile.chain: profile for profile in CHAIN_PROFILES}
_BY_CHAIN_ID = {profile.chain_id: profile for profile in CHAIN_PROFILES}


def profile_for(chain: Chain) -> ChainProfile:
    """Return the analytical-layer profile for a chain."""

    try:
        return _BY_CHAIN[chain]
    except KeyError:
        raise ValueError(f"No profile is defined for chain {chain!r}.") from None


def profile_for_chain_id(chain_id: int) -> ChainProfile | None:
    """Return the profile for a chain id from the database, or None if unknown."""

    return _BY_CHAIN_ID.get(int(chain_id))
