"""Choose one display name per product from the names each chain publishes.

The same barcode (``item_code``) is sold by several chains, and each chain
publishes its own ``ItemName``. Some feeds cut names at a fixed length
(Shufersal, and part of Super Bareket's feed, at 24 characters; Rami Levy,
Osher Ad, Keshet Teamim, Yochananof and Carrefour at 20), so keeping "the name from the last file
loaded" throws away the full name another chain publishes.

Rule, applied per item_code:

1. Compare names after collapsing whitespace.
2. If every name is a prefix of the longest one (or all are equal), the
   shorter ones are cut-off copies: keep the longest. Match: ``prefix``
   (``identical`` when they are all equal, ``single`` with one chain).
3. Otherwise the chains word the product differently (``conflict``). Drop
   names that sit exactly at their chain's known length cap, since those
   are probably cut, unless every name is capped; then keep the longest of
   what is left. Ties go to the most recent extraction, then to the lowest
   chain id, so the result is deterministic.

The chosen name is stored as the chain wrote it (only trimmed); whitespace
is collapsed for comparing and measuring length, never in the stored value.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import Enum

from src.data_extraction.data_extraction_config import (
    CARREFOUR_CHAIN_ID,
    KESHET_TEAMIM_CHAIN_ID,
    OSHER_AD_CHAIN_ID,
    RAMI_LEVY_CHAIN_ID,
    SHUFERSAL_CHAIN_ID,
    SUPER_BAREKET_CHAIN_ID,
    YOCHANANOF_CHAIN_ID,
)

# ItemName length at which a chain's feed cuts names. A name of exactly this
# length is probably cut off. Measured on grocery.product_chain_names after
# the 2026-11-28 full refresh:
# - Shufersal: 35.7 % of names exactly 24 (most of its feed stops at 24).
# - Rami Levy: no name longer than 20, 65.2 % exactly 20.
# - Victory: names up to 50, only 4.5 % at 24 and 4.1 % at 20: no cap.
# Measured on a sample load (3 stores per chain, 2026-11-28/29 files, PR adding the chains):
# - Osher Ad: no name longer than 20, 69.8 % exactly 20 (7,898 names).
# - Keshet Teamim: no name longer than 20, 62.3 % exactly 20 (19,713 names).
# - Yochananof: 53.5 % exactly 20; 20 of 12,990 names are longer (up to 38),
#   so the feed cuts at 20 with rare exceptions.
# - Tiv Taam: names up to 49, 69.1 % longer than 24, 4.4 % at 20: no cap.
# - Mahsanei HaShuk: names up to 50, 34.5 % longer than 24, 5.9 % at 20: no cap.
# Sample of 3 stores each, 2026-11-29:
# - Carrefour: no name longer than 20, 69.2 % exactly 20 (14,887 names).
# - Super Bareket: names up to 72 and 46.9 % longer than 24, but 1,534 names are
#   exactly 24 against about 350 at each length around it: part of its feed cuts at
#   24, so a 24-character name is probably cut.
# - Hatzi Hinam (all 13 stores): names up to 100, 59.3 % longer than 24, no spike at
#   any length: no cap.
CHAIN_NAME_LENGTH_CAPS: Mapping[str, int] = {
    SHUFERSAL_CHAIN_ID: 24,
    RAMI_LEVY_CHAIN_ID: 20,
    OSHER_AD_CHAIN_ID: 20,
    KESHET_TEAMIM_CHAIN_ID: 20,
    YOCHANANOF_CHAIN_ID: 20,
    CARREFOUR_CHAIN_ID: 20,
    SUPER_BAREKET_CHAIN_ID: 24,
}


class NameMatch(str, Enum):
    SINGLE = "single"
    IDENTICAL = "identical"
    PREFIX = "prefix"
    CONFLICT = "conflict"


@dataclass(frozen=True)
class ChainItemName:
    item_code: int
    chain_id: str
    item_name: str
    extraction_date: date | None = None


@dataclass(frozen=True)
class ChosenItemName:
    item_code: int
    item_name: str
    chain_id: str
    match: NameMatch


def normalize_name(name: str) -> str:
    """Strip and collapse runs of whitespace (feeds pad names inconsistently)."""

    return " ".join(name.split())


def is_capped(candidate: ChainItemName) -> bool:
    cap = CHAIN_NAME_LENGTH_CAPS.get(str(candidate.chain_id))
    return cap is not None and len(candidate.item_name) == cap


def _rank_key(candidate: ChainItemName) -> tuple[int, date, int]:
    # Longest normalized name first, then most recent extraction, then lowest chain id.
    newest = candidate.extraction_date or date.min
    return (-len(normalize_name(candidate.item_name)), -newest.toordinal(), int(candidate.chain_id))


def classify_names(candidates: Sequence[ChainItemName]) -> NameMatch:
    names = [normalize_name(c.item_name) for c in candidates]
    if len(names) == 1:
        return NameMatch.SINGLE
    if len(set(names)) == 1:
        return NameMatch.IDENTICAL
    longest = max(names, key=len)
    if all(longest.startswith(name) for name in names):
        return NameMatch.PREFIX
    return NameMatch.CONFLICT


def choose_item_name(candidates: Sequence[ChainItemName]) -> ChosenItemName:
    """Pick the display name for one item_code from its per-chain names."""

    usable = [c for c in candidates if c.item_name and normalize_name(c.item_name)]
    if not usable:
        raise ValueError("choose_item_name needs at least one non-empty name")
    if len({c.item_code for c in usable}) != 1:
        raise ValueError("choose_item_name expects names for a single item_code")

    match = classify_names(usable)
    pool = usable
    if match is NameMatch.CONFLICT:
        uncapped = [c for c in usable if not is_capped(c)]
        pool = uncapped or usable

    best = min(pool, key=_rank_key)
    return ChosenItemName(
        item_code=best.item_code,
        item_name=best.item_name.strip(),
        chain_id=str(best.chain_id),
        match=match,
    )


def choose_item_names(candidates: Sequence[ChainItemName]) -> list[ChosenItemName]:
    """Group names by item_code and choose one per product."""

    grouped: dict[int, list[ChainItemName]] = {}
    for candidate in candidates:
        if candidate.item_name and normalize_name(candidate.item_name):
            grouped.setdefault(candidate.item_code, []).append(candidate)
    return [choose_item_name(group) for _, group in sorted(grouped.items())]
