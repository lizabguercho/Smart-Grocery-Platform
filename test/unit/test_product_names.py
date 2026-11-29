from datetime import date

import pytest

from src.data_extraction.data_extraction_config import (
    CARREFOUR_CHAIN_ID,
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
from src.database_loader.product_names import (
    ChainItemName,
    NameMatch,
    choose_item_name,
    choose_item_names,
    classify_names,
    is_capped,
)

CODE = 7290000000001
SHUFERSAL_CUT = "שעועית שחורה שימורים 439"  # 24 characters, Shufersal cap
FULL = "שעועית שחורה שימורים 439 גרם"


def name(chain_id: str, text: str, day: int = 1, code: int = CODE) -> ChainItemName:
    return ChainItemName(code, chain_id, text, date(2026, 8, day))


def test_shufersal_cut_fixture_is_at_cap() -> None:
    assert len(SHUFERSAL_CUT) == 24
    assert is_capped(name(SHUFERSAL_CHAIN_ID, SHUFERSAL_CUT))
    assert not is_capped(name(RAMI_LEVY_CHAIN_ID, SHUFERSAL_CUT))


def test_single_name_is_kept() -> None:
    chosen = choose_item_name([name(SHUFERSAL_CHAIN_ID, SHUFERSAL_CUT)])
    assert chosen.item_name == SHUFERSAL_CUT
    assert chosen.match is NameMatch.SINGLE


def test_cut_off_prefix_loses_to_full_name() -> None:
    chosen = choose_item_name(
        [name(SHUFERSAL_CHAIN_ID, SHUFERSAL_CUT, day=5), name(RAMI_LEVY_CHAIN_ID, FULL, day=1)]
    )
    assert chosen.item_name == FULL
    assert chosen.chain_id == RAMI_LEVY_CHAIN_ID
    assert chosen.match is NameMatch.PREFIX


def test_prefix_check_ignores_whitespace_differences() -> None:
    names = [name(SHUFERSAL_CHAIN_ID, "קובה חמוסטה 500"), name(VICTORY_CHAIN_ID, "קובה  חמוסטה 500  גרם")]
    assert classify_names(names) is NameMatch.PREFIX
    # Stored as the chain wrote it, only trimmed.
    assert choose_item_name(names).item_name == "קובה  חמוסטה 500  גרם"


def test_identical_names_prefer_most_recent_then_lowest_chain() -> None:
    chosen = choose_item_name(
        [name(VICTORY_CHAIN_ID, FULL, day=2), name(RAMI_LEVY_CHAIN_ID, FULL, day=2)]
    )
    assert chosen.match is NameMatch.IDENTICAL
    assert chosen.chain_id == RAMI_LEVY_CHAIN_ID  # lower chain id on a full tie

    chosen = choose_item_name(
        [name(VICTORY_CHAIN_ID, FULL, day=3), name(RAMI_LEVY_CHAIN_ID, FULL, day=2)]
    )
    assert chosen.chain_id == VICTORY_CHAIN_ID


def test_conflict_keeps_longest_name() -> None:
    chosen = choose_item_name(
        [name(RAMI_LEVY_CHAIN_ID, "סוללות AA דורסל 4 יח"), name(VICTORY_CHAIN_ID, "רביעיית סוללות AA דורסל אופטימום")]
    )
    assert chosen.match is NameMatch.CONFLICT
    assert chosen.chain_id == VICTORY_CHAIN_ID


def test_conflict_skips_name_at_chain_cap() -> None:
    capped = "רביעיית סוללות AA דורסל "  # 24 characters with the trailing space
    capped = capped[:24]
    assert len(capped) == 24
    chosen = choose_item_name(
        [name(SHUFERSAL_CHAIN_ID, capped), name(RAMI_LEVY_CHAIN_ID, "סוללות דורסל AA x4")]
    )
    assert chosen.match is NameMatch.CONFLICT
    assert chosen.chain_id == RAMI_LEVY_CHAIN_ID


def test_conflict_with_only_capped_names_still_returns_one() -> None:
    chosen = choose_item_name([name(SHUFERSAL_CHAIN_ID, SHUFERSAL_CUT)] * 2)
    assert chosen.item_name == SHUFERSAL_CUT


def test_empty_or_mixed_input_is_rejected() -> None:
    with pytest.raises(ValueError):
        choose_item_name([name(SHUFERSAL_CHAIN_ID, "  ")])
    with pytest.raises(ValueError):
        choose_item_name([name(SHUFERSAL_CHAIN_ID, "a", code=1), name(VICTORY_CHAIN_ID, "b", code=2)])


def test_choose_item_names_groups_by_code_and_skips_blank() -> None:
    chosen = choose_item_names(
        [
            name(SHUFERSAL_CHAIN_ID, SHUFERSAL_CUT, code=2),
            name(RAMI_LEVY_CHAIN_ID, FULL, code=2),
            name(VICTORY_CHAIN_ID, "חלב 3%", code=1),
            name(SHUFERSAL_CHAIN_ID, "", code=3),
        ]
    )
    assert [(c.item_code, c.item_name) for c in chosen] == [(1, "חלב 3%"), (2, FULL)]


def test_rami_levy_name_at_20_characters_is_capped() -> None:
    cut = "דאב רולאון נשים אורג"  # Rami Levy, 20 characters, cut mid-word
    assert len(cut) == 20
    assert is_capped(name(RAMI_LEVY_CHAIN_ID, cut))
    assert not is_capped(name(VICTORY_CHAIN_ID, cut))


def test_conflict_prefers_uncapped_victory_over_both_capped_chains() -> None:
    # Product 59096900 on the home server, 2026-11-28.
    chosen = choose_item_name(
        [
            name(SHUFERSAL_CHAIN_ID, "דאו. דאב רול מלפפונים50מ"),
            name(RAMI_LEVY_CHAIN_ID, "דאב רולאון נשים ניחו"),
            name(VICTORY_CHAIN_ID, "דאודורנט רולאון מלפפונים"),
        ]
    )
    assert chosen.match is NameMatch.CONFLICT
    assert chosen.chain_id == VICTORY_CHAIN_ID


def test_conflict_skips_capped_rami_levy_name_even_when_longest() -> None:
    chosen = choose_item_name(
        [name(RAMI_LEVY_CHAIN_ID, "פאסאטה מוטי - רוטב ע"), name(VICTORY_CHAIN_ID, "רסק עגבניות מוטי")]
    )
    assert chosen.match is NameMatch.CONFLICT
    assert chosen.chain_id == VICTORY_CHAIN_ID


@pytest.mark.parametrize(
    "chain_id",
    [OSHER_AD_CHAIN_ID, KESHET_TEAMIM_CHAIN_ID, YOCHANANOF_CHAIN_ID, CARREFOUR_CHAIN_ID],
)
def test_new_chains_cut_names_at_20_characters(chain_id: str) -> None:
    cut = "לקקנים בטעם פירות מי"  # real Osher Ad name, cut at 20
    assert len(cut) == 20

    assert is_capped(name(chain_id, cut))
    assert not is_capped(name(chain_id, cut[:19]))


@pytest.mark.parametrize("chain_id", [TIV_TAAM_CHAIN_ID, MAHSANEI_HASHUK_CHAIN_ID])
def test_tiv_taam_and_mahsanei_hashuk_have_no_cap(chain_id: str) -> None:
    assert not is_capped(name(chain_id, "x" * 20))
    assert not is_capped(name(chain_id, "x" * 24))


def test_super_bareket_24_character_names_count_as_cut() -> None:
    cut = "נקניק תה טירת צבי מעדניה"  # real Super Bareket name, 24 characters
    assert len(cut) == 24

    assert is_capped(name(SUPER_BAREKET_CHAIN_ID, cut))
    assert not is_capped(name(SUPER_BAREKET_CHAIN_ID, cut[:20]))
