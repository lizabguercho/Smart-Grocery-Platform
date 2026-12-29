"""Tests for the grocery SQL tools, against a fake database."""

from __future__ import annotations

import re
from decimal import Decimal

import pytest
from pydantic_ai import ModelRetry

from src.agent_platform.grocery.deps import AgentDeps
from src.agent_platform.grocery.grocery_toolset import (
    MAX_SEARCH_LIMIT,
    BasketItemInput,
    build_grocery_toolset,
)
from src.agent_platform.grocery.product_search import (
    build_search_patterns,
    iter_search_patterns,
    localize_search_terms,
    match_patterns,
    search_products_with_prices,
    search_rank_patterns,
)
from src.agent_platform.grocery.records import NO_CLASSIFICATION_DATA_NOTE
from test.unit.conftest import FakeGroceryDatabase, StubRunContext

# Each fragment appears in exactly one statement in queries.py.
FIND_PRODUCTS = "grocery.products AS p"
COMPARE_PRICES = "cp.median_price\nFROM grocery.price_comparison"
COMPARE_BASKET = "WHERE pc.item_code = ANY(%s)"
CHEAPEST_SUMMARY = "considered"
CATEGORY_SUMMARY = "product_classification AS pcl"
OVERVIEW = "products_in_many_chains"

SHUFERSAL = 7290027600007
RAMI_LEVY = 7290058140886
VICTORY = 7290696200003
YOCHANANOF = 7290803800003
OSHER_AD = 7290103152017


def compare_rows(*prices: tuple[int, Decimal | None]) -> list[tuple]:
    """COMPARE_PRODUCT_PRICES_SQL rows: one per chain that prices the product."""

    return [(7290001, "חלב 3%", "תנובה", chain_id, price) for chain_id, price in prices]


def basket_rows(
    item_code: int, name: str, prices: dict[int, Decimal | None]
) -> list[tuple]:
    """COMPARE_BASKET_PRICES_SQL rows: one per chain that prices the barcode."""

    return [
        (item_code, name, None, chain_id, price) for chain_id, price in prices.items()
    ]
CATEGORIES = "SELECT DISTINCT category"


@pytest.fixture
def toolset():
    return build_grocery_toolset()


def call(toolset, name: str, database: FakeGroceryDatabase, **kwargs):
    """Invoke a tool's underlying function with a stub run context."""

    function = toolset.tools[name].function
    return function(StubRunContext(deps=AgentDeps(database=database)), **kwargs)


def test_build_search_patterns_broadens_pack_size_phrasing() -> None:
    sets = build_search_patterns("ביצים 12 יחידות")

    assert sets[0] == ["%ביצים%", "%12%", "%יחידות%"]
    assert ["%ביצים%", "%12%"] in sets
    assert sets[-1] == ["%ביצים%"]


def test_build_search_patterns_match_words_in_any_order() -> None:
    # The catalogue writes "פסטה ספגטי מס 8 500 גרם-אסם": brand after size.
    sets = build_search_patterns("ספגטי אסם 500")

    assert ["%ספגטי%", "%אסם%", "%500%"] in sets


def test_build_search_patterns_do_not_stop_at_the_exact_phrase() -> None:
    # The phrase alone found a 55 g pack sold in 3 chains and hid "קפה טורקי
    # 200 גרם עלית", sold in 10. Phrase matches are only listed first.
    sets = build_search_patterns("קפה טורקי עלית")

    assert sets == [["%קפה%", "%טורקי%", "%עלית%"]]
    assert search_rank_patterns(sets[0])[1] == "קפה +טורקי +עלית"


def test_build_search_patterns_never_search_sizes_alone() -> None:
    # "3%" alone matched bin bags and diapers before the Hebrew variant ran.
    assert build_search_patterns("milk 3% 1L") == [
        ["%milk%", "%3%%", "%1L%"],
    ]


def test_build_search_patterns_drop_latin_words_then_sizes() -> None:
    sets = build_search_patterns("Barilla ספגטי 500")

    assert ["%ספגטי%", "%500%"] in sets
    assert sets[-1] == ["%ספגטי%"]


def test_localize_search_terms_translates_common_english_grocery_words() -> None:
    variants = localize_search_terms("milk 3% 1L")

    assert variants == ["milk 3% 1L", "חלב 3% 1 ל"]


def test_localize_search_terms_translates_brands_and_units_in_mixed_queries() -> None:
    assert localize_search_terms("Osem spaghetti")[-1] == "אסם ספגטי"
    assert localize_search_terms("חלב 3% 1L")[-1] == "חלב 3% 1 ל"
    assert localize_search_terms("Bamba 80g")[-1] == "במבה 80"


def test_localize_search_terms_corrects_a_misspelled_hebrew_brand() -> None:
    assert localize_search_terms("קפה טורקי אליט") == ["קפה טורקי עלית"]
    assert localize_search_terms("אלית coffee") == ["עלית coffee", "עלית קפה"]


def test_localize_search_terms_corrects_whole_words_only() -> None:
    assert localize_search_terms("קפה קואליטה") == ["קפה קואליטה"]


def test_localize_search_terms_translates_turkish_coffee() -> None:
    assert localize_search_terms("Elite Turkish coffee")[-1] == "עלית טורקי קפה"


@pytest.mark.anyio
async def test_find_products_never_searches_the_misspelled_brand(toolset) -> None:
    """Without ו and י, "אליט" is also part of "אלטרנטיב" and "קואליטה"."""

    database = FakeGroceryDatabase()
    await call(toolset, "find_products", database, name_query="קפה אליט")

    searched = [params[0] for _, params in database.executed]
    assert ["%קפה%", "%עלית%"] in searched
    assert not any("אליט" in term for patterns in searched for term in patterns)


def test_iter_search_patterns_includes_hebrew_alias_for_thai_rice() -> None:
    sets = iter_search_patterns("Thai rice 1kg")

    assert ["%אורז%", "%תאילנדי%", "%1%", "%ק%"] in sets


@pytest.mark.anyio
async def test_find_products_localizes_english_milk_query(toolset) -> None:
    class SelectiveDatabase(FakeGroceryDatabase):
        async def fetch_all(self, sql: str, params: tuple = ()) -> list[tuple]:
            self.executed.append((sql, tuple(params)))
            patterns = params[0] if params else []
            if "%חלב%" in patterns:
                return [(7290004131074, "חלב בקרטון 3% שומן 1 ל", "תנובה", True, 11)]
            return []

    database = SelectiveDatabase()
    result = await call(
        toolset, "find_products", database, name_query="milk 3% 1L"
    )

    assert result.match_count == 1
    assert result.matches[0].item_code == 7290004131074
    assert any("%חלב%" in params[0] for _, params in database.executed)


@pytest.mark.anyio
async def test_find_products_searches_with_a_wildcard_pattern(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={FIND_PRODUCTS: [(7290001, "חלב 3%", "תנובה", True, 9)]}
    )

    result = await call(toolset, "find_products", database, name_query="חלב")

    assert result.match_count == 1
    assert result.matches[0].item_code == 7290001
    assert result.matches[0].is_comparable is True
    assert result.matches[0].chain_count == 9
    assert database.params_for(FIND_PRODUCTS)[0] == ["%חלב%"]


@pytest.mark.anyio
async def test_find_products_retries_with_broader_pattern_when_phrase_misses(
    toolset,
) -> None:
    """Exact 'ביצים 12 יחידות' misses; the words without 'יחידות' still hit."""

    class SelectiveDatabase(FakeGroceryDatabase):
        async def fetch_all(self, sql: str, params: tuple = ()) -> list[tuple]:
            self.executed.append((sql, tuple(params)))
            patterns = params[0] if params else []
            if patterns == ["%ביצים%", "%12%"]:
                return [(7290001201848, "ביצים אורגני 12 M", "כללי", True, 4)]
            return []

    database = SelectiveDatabase()
    result = await call(
        toolset, "find_products", database, name_query="ביצים 12 יחידות"
    )

    assert result.match_count == 1
    assert result.matches[0].item_name == "ביצים אורגני 12 M"
    assert any(params[0] == ["%ביצים%", "%12%"] for _, params in database.executed)


@pytest.mark.anyio
async def test_find_products_ranks_by_the_searched_word(toolset) -> None:
    database = FakeGroceryDatabase(rows={FIND_PRODUCTS: []})

    await call(toolset, "find_products", database, name_query="חלב 3%")

    patterns, alone, phrase, starts, _limit = database.params_for(FIND_PRODUCTS)
    assert patterns == ["%חלב%", "%3%%"]
    assert (alone, phrase, starts) == search_rank_patterns(patterns)


@pytest.mark.parametrize(
    ("name", "starts", "alone"),
    [
        ("חלב תנובה 3% 1 ליטר", True, True),
        ("חלב1%קרט 2ל", True, True),
        ("שוקולד חלב", False, True),
        ("ריבת חלב 370 גר", False, True),
        ("חלבה שקיל", False, False),
        ("סחלב פלנפוסיס", False, False),
        ("עוגת חמאה חלבי", False, False),
    ],
)
def test_search_rank_patterns_tell_a_whole_word_from_part_of_one(
    name: str, starts: bool, alone: bool
) -> None:
    # PostgreSQL's ~* uses these regexes; Python's re reads them the same way.
    word_regex, _, start_regex = search_rank_patterns(["%חלב%"])

    assert bool(re.search(start_regex, name, re.IGNORECASE)) is starts
    assert bool(re.search(word_regex, name, re.IGNORECASE)) is alone


def test_search_rank_patterns_use_the_first_hebrew_word() -> None:
    _, _, start_regex = search_rank_patterns(["%Tnuva%", "%חלב%", "%3%%"])

    assert start_regex.startswith("^חלב")


@pytest.mark.anyio
async def test_find_products_trims_the_search_term(toolset) -> None:
    database = FakeGroceryDatabase(rows={FIND_PRODUCTS: []})

    await call(toolset, "find_products", database, name_query="  milk  ")

    assert database.params_for(FIND_PRODUCTS)[0] == ["%חלב%"]


@pytest.mark.anyio
async def test_find_products_caps_the_limit(toolset) -> None:
    database = FakeGroceryDatabase(rows={FIND_PRODUCTS: []})

    await call(toolset, "find_products", database, name_query="milk", limit=10_000)

    assert database.params_for(FIND_PRODUCTS)[-1] == MAX_SEARCH_LIMIT


@pytest.mark.anyio
async def test_find_products_asks_the_model_again_on_an_empty_term(toolset) -> None:
    database = FakeGroceryDatabase()

    with pytest.raises(ModelRetry):
        await call(toolset, "find_products", database, name_query="   ")


@pytest.mark.anyio
async def test_compare_prices_reports_the_cheapest_chain_and_saving(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_PRICES: compare_rows(
                (SHUFERSAL, Decimal("7.50")),
                (RAMI_LEVY, Decimal("6.90")),
                (VICTORY, Decimal("7.90")),
            )
        }
    )

    result = await call(toolset, "compare_product_prices", database, item_code=7290001)

    assert result.cheapest_chains == ["Rami Levy"]
    assert result.cheapest_price == 6.90
    assert result.most_expensive_price == 7.90
    assert result.absolute_saving == 1.00
    assert result.percent_saving == pytest.approx(12.7, abs=0.1)
    assert result.available_chain_count == 3
    assert database.params_for(COMPARE_PRICES) == (7290001,)


@pytest.mark.anyio
async def test_compare_prices_covers_the_new_chains(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_PRICES: compare_rows(
                (OSHER_AD, Decimal("4.90")),
                (SHUFERSAL, Decimal("6.90")),
                (YOCHANANOF, Decimal("4.90")),
            )
        }
    )

    result = await call(toolset, "compare_product_prices", database, item_code=7290001)

    # Ties are listed in display order (CHAIN_PROFILES), not in SQL order.
    assert result.cheapest_chains == ["Yochananof", "Osher Ad"]
    assert result.available_chain_count == 3


@pytest.mark.anyio
async def test_compare_prices_reports_every_tied_chain(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_PRICES: compare_rows(
                (SHUFERSAL, Decimal("5.00")),
                (RAMI_LEVY, Decimal("5.00")),
                (VICTORY, Decimal("6.00")),
            )
        }
    )

    result = await call(toolset, "compare_product_prices", database, item_code=7290001)

    assert result.cheapest_chains == ["Shufersal", "Rami Levy"]


@pytest.mark.anyio
async def test_compare_prices_lists_every_chain_and_keeps_missing_ones_as_none(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_PRICES: compare_rows(
                (SHUFERSAL, Decimal("5.00")), (VICTORY, Decimal("6.00"))
            )
        }
    )

    result = await call(toolset, "compare_product_prices", database, item_code=7290001)

    prices = {price.chain: price.price for price in result.prices}
    # A chain that does not stock the product must stay None, never become 0.0.
    assert prices["Rami Levy"] is None
    assert prices["Mahsanei HaShuk"] is None
    assert len(result.prices) == 11
    assert result.available_chain_count == 2


@pytest.mark.anyio
async def test_compare_prices_names_an_unknown_chain_by_its_id(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_PRICES: compare_rows(
                (SHUFERSAL, Decimal("5.00")), (7290000000000, Decimal("4.00"))
            )
        }
    )

    result = await call(toolset, "compare_product_prices", database, item_code=7290001)

    assert result.cheapest_chains == ["7290000000000"]


@pytest.mark.anyio
async def test_compare_prices_asks_the_model_again_for_an_unknown_product(
    toolset,
) -> None:
    database = FakeGroceryDatabase(rows={})

    with pytest.raises(ModelRetry, match="find_products"):
        await call(toolset, "compare_product_prices", database, item_code=1)


def summary_rows(products: int, tied: int, *chains: tuple[int, int, int, int]) -> list[tuple]:
    """CHEAPEST_CHAIN_SUMMARY_SQL rows: (chain_id, priced, outright, best_or_tied) each."""

    return [(products, tied, *chain) for chain in chains]


@pytest.mark.anyio
async def test_cheapest_chain_summary_separates_outright_wins_from_ties(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            CHEAPEST_SUMMARY: summary_rows(
                100,
                20,
                (VICTORY, 80, 10, 15),
                (RAMI_LEVY, 90, 50, 60),
                (SHUFERSAL, 95, 20, 25),
                (YOCHANANOF, 40, 5, 20),
            )
        }
    )

    result = await call(toolset, "cheapest_chain_summary", database)

    assert result.products_considered == 100
    assert [chain.chain for chain in result.chains] == [
        "Shufersal",
        "Rami Levy",
        "Victory",
        "Yochananof",
    ]
    by_chain = {chain.chain: chain for chain in result.chains}
    assert by_chain["Rami Levy"].outright_wins == 50
    assert by_chain["Rami Levy"].best_or_tied == 60
    assert by_chain["Rami Levy"].outright_win_share_percent == 50.0
    assert by_chain["Yochananof"].products_priced == 40
    assert by_chain["Yochananof"].win_rate_percent == 50.0
    assert result.tied_products == 20
    assert result.tied_share_percent == 20.0


@pytest.mark.anyio
async def test_cheapest_chain_summary_defaults_to_two_chains(toolset) -> None:
    database = FakeGroceryDatabase(rows={CHEAPEST_SUMMARY: []})

    await call(toolset, "cheapest_chain_summary", database)

    assert database.params_for(CHEAPEST_SUMMARY) == (2,)


@pytest.mark.anyio
async def test_cheapest_chain_summary_accepts_a_higher_minimum(toolset) -> None:
    database = FakeGroceryDatabase(rows={CHEAPEST_SUMMARY: []})

    await call(toolset, "cheapest_chain_summary", database, minimum_chains=3)

    assert database.params_for(CHEAPEST_SUMMARY) == (3,)


@pytest.mark.anyio
async def test_cheapest_chain_summary_clamps_an_impossible_minimum(toolset) -> None:
    database = FakeGroceryDatabase(rows={CHEAPEST_SUMMARY: []})

    await call(toolset, "cheapest_chain_summary", database, minimum_chains=99)

    assert database.params_for(CHEAPEST_SUMMARY) == (11,)


@pytest.mark.anyio
async def test_cheapest_chain_summary_handles_an_empty_result(toolset) -> None:
    database = FakeGroceryDatabase(rows={CHEAPEST_SUMMARY: []})

    result = await call(toolset, "cheapest_chain_summary", database)

    assert result.products_considered == 0
    assert result.chains == []
    assert result.tied_share_percent == 0.0


@pytest.mark.anyio
async def test_category_summary_says_so_when_no_categories_exist(toolset) -> None:
    database = FakeGroceryDatabase(rows={CATEGORY_SUMMARY: []})

    result = await call(toolset, "category_price_summary", database)

    assert result.rows == []
    assert result.classified_products == 0
    assert result.note == NO_CLASSIFICATION_DATA_NOTE


@pytest.mark.anyio
async def test_category_summary_reports_per_chain_counts(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={
            CATEGORY_SUMMARY: [
                ("Dairy & Eggs", 40, Decimal("9.10"), SHUFERSAL, 10),
                ("Dairy & Eggs", 40, Decimal("9.10"), RAMI_LEVY, 25),
                ("Dairy & Eggs", 40, Decimal("9.10"), OSHER_AD, 7),
                ("Snacks", 12, Decimal("5.00"), None, 0),
            ]
        }
    )

    result = await call(
        toolset, "category_price_summary", database, category="Dairy & Eggs"
    )

    assert result.classified_products == 52
    assert [row.category for row in result.rows] == ["Dairy & Eggs", "Snacks"]
    assert result.rows[0].chain_best_or_tied["Rami Levy"] == 25
    assert result.rows[0].chain_best_or_tied["Osher Ad"] == 7
    assert result.rows[0].chain_best_or_tied["Victory"] == 0
    assert set(result.rows[1].chain_best_or_tied.values()) == {0}
    assert result.rows[0].average_cheapest_price == 9.10
    assert result.note != NO_CLASSIFICATION_DATA_NOTE


@pytest.mark.anyio
async def test_category_summary_passes_the_category_as_a_parameter(toolset) -> None:
    database = FakeGroceryDatabase(rows={CATEGORY_SUMMARY: []})

    await call(toolset, "category_price_summary", database, category="Beverages")

    params = database.params_for(CATEGORY_SUMMARY)
    # The category is bound twice: the statement uses it for both the
    # "no filter" check and the equality test.
    assert params[0] == "Beverages"
    assert params[1] == "Beverages"


@pytest.mark.anyio
async def test_overview_reports_counts_and_categories(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={
            OVERVIEW: [(61768, 14816, 6435, 0, 587)],
            CATEGORIES: [("Dairy & Eggs",), ("Snacks",)],
        }
    )

    result = await call(toolset, "database_overview", database)

    assert result.products == 61768
    assert result.comparable_products == 14816
    assert result.products_in_many_chains == 6435
    assert result.many_chains_threshold == 3
    assert database.params_for(OVERVIEW) == (3,)
    assert result.classified_products == 0
    assert result.available_categories == ["Dairy & Eggs", "Snacks"]
    assert result.chains == [
        "Shufersal",
        "Rami Levy",
        "Victory",
        "Yochananof",
        "Osher Ad",
        "Tiv Taam",
        "Keshet Teamim",
        "Mahsanei HaShuk",
        "Carrefour",
        "Super Bareket",
        "Hatzi Hinam",
    ]


@pytest.mark.anyio
async def test_every_tool_has_a_description_for_the_model(toolset) -> None:
    for name, tool in toolset.tools.items():
        assert tool.description, f"{name} has no description"


def test_toolset_exposes_only_the_expected_tools(toolset) -> None:
    assert sorted(toolset.tools) == [
        "category_price_summary",
        "cheapest_chain_summary",
        "compare_basket_prices",
        "compare_product_prices",
        "database_overview",
        "find_products",
        "get_typical_weekly_basket",
    ]


@pytest.mark.anyio
async def test_get_typical_weekly_basket_returns_curated_shared_barcode_lines(
    toolset,
) -> None:
    database = FakeGroceryDatabase()

    result = await call(toolset, "get_typical_weekly_basket", database)

    assert result.name == "israeli_typical_weekly_basket"
    assert result.chat_total_lines == 10
    assert result.lines[0].item_code == 7290004131074
    assert result.lines[0].quantity == 2
    assert "Israeli" in result.description or "israeli" in result.name
    assert any(not line.include_in_chat_total for line in result.lines)
    assert "docs/weekly_basket_results.md" in result.source


@pytest.mark.anyio
async def test_compare_basket_prices_totals_single_chain_and_mixed_store(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(
                101,
                "חלב",
                {
                    SHUFERSAL: Decimal("7.50"),
                    RAMI_LEVY: Decimal("6.90"),
                    VICTORY: Decimal("7.90"),
                },
            )
            + basket_rows(
                202,
                "לחם",
                {
                    SHUFERSAL: Decimal("8.00"),
                    RAMI_LEVY: Decimal("7.50"),
                    VICTORY: Decimal("8.00"),
                },
            )
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[
            BasketItemInput(item_code=101, quantity=2),
            BasketItemInput(item_code=202, quantity=1),
        ],
    )

    assert result.requested_lines == 2
    assert result.compared_lines == 2
    assert result.missing_item_codes == []
    by_chain = {total.chain: total for total in result.single_chain_totals}
    assert by_chain["Rami Levy"].total == pytest.approx(21.30)
    assert by_chain["Shufersal"].total == pytest.approx(23.00)
    assert by_chain["Victory"].total == pytest.approx(23.80)
    assert by_chain["Rami Levy"].is_complete is True
    assert by_chain["Rami Levy"].extra_cost_vs_cheapest == pytest.approx(0.0)
    assert by_chain["Victory"].extra_cost_vs_cheapest == pytest.approx(2.50)
    assert result.cheapest_single_chains == ["Rami Levy"]
    assert result.cheapest_single_total == pytest.approx(21.30)
    assert result.single_chain_absolute_saving == pytest.approx(2.50)
    assert result.single_chain_percent_saving == pytest.approx(10.5, abs=0.1)
    assert result.mixed_store_total == pytest.approx(21.30)
    assert result.mixed_vs_cheapest_single_absolute_saving == pytest.approx(0.0)
    assert result.lines[0].item_name_en is None
    milk, bread = result.lines
    assert milk.most_expensive_chains == ["Victory"]
    assert milk.most_expensive_line_total == pytest.approx(15.80)
    assert bread.most_expensive_chains == ["Shufersal", "Victory"]
    assert bread.most_expensive_line_total == pytest.approx(8.00)
    # Rami Levy is the cheapest complete chain: each line's price there.
    assert milk.price_at_cheapest_chain == pytest.approx(13.80)
    assert bread.price_at_cheapest_chain == pytest.approx(7.50)
    assert result.chains_compared == ["Rami Levy", "Shufersal", "Victory"]
    assert result.complete_chain_count == 3
    assert database.params_for(COMPARE_BASKET)[0] == [101, 202]


@pytest.mark.anyio
async def test_compare_basket_prices_attaches_english_names_for_typical_skus(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(
                7290004131074,
                "חלב בקרטון 3% שומן 1 ל",
                {
                    SHUFERSAL: Decimal("7.35"),
                    RAMI_LEVY: Decimal("7.20"),
                    VICTORY: Decimal("7.35"),
                },
            )
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[BasketItemInput(item_code=7290004131074, quantity=2)],
    )

    assert result.lines[0].item_name_en == "Milk 3% 1 L carton"
    assert result.lines[0].item_name == "חלב בקרטון 3% שומן 1 ל"


@pytest.mark.anyio
async def test_compare_basket_prices_excludes_missing_codes_and_null_prices(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(
                101,
                "חלב",
                {SHUFERSAL: Decimal("5.00"), VICTORY: Decimal("6.00")},
            )
            + basket_rows(
                202, "לחם", {SHUFERSAL: Decimal("8.00"), RAMI_LEVY: None}
            )
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[
            BasketItemInput(item_code=101, quantity=1),
            BasketItemInput(item_code=202, quantity=1),
            BasketItemInput(item_code=999, quantity=1),
        ],
    )

    assert result.missing_item_codes == [999]
    assert result.compared_lines == 2
    by_chain = {total.chain: total for total in result.single_chain_totals}
    # Rami Levy's only row has a NULL price, so it prices no line at all.
    assert "Rami Levy" not in by_chain
    assert by_chain["Victory"].total == pytest.approx(6.00)
    assert by_chain["Victory"].missing_item_codes == [202]
    assert by_chain["Victory"].is_complete is False
    assert by_chain["Shufersal"].is_complete is True
    assert by_chain["Shufersal"].total == pytest.approx(13.00)
    assert result.mixed_store_total == pytest.approx(13.00)
    # One complete chain: it wins, but there is nothing to save against.
    assert result.cheapest_single_chains == ["Shufersal"]
    assert result.most_expensive_single_total is None
    assert result.single_chain_absolute_saving is None
    assert result.single_chain_percent_saving is None
    assert by_chain["Shufersal"].extra_cost_vs_cheapest == pytest.approx(0.0)
    # A partial total is not comparable, so no (negative) extra cost.
    assert by_chain["Victory"].extra_cost_vs_cheapest is None


@pytest.mark.anyio
async def test_compare_basket_prices_names_no_winner_when_no_chain_is_complete(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(101, "חלב", {SHUFERSAL: Decimal("5.00")})
            + basket_rows(202, "לחם", {VICTORY: Decimal("8.00")})
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[
            BasketItemInput(item_code=101, quantity=1),
            BasketItemInput(item_code=202, quantity=1),
        ],
    )

    assert all(not total.is_complete for total in result.single_chain_totals)
    assert result.cheapest_single_chains == []
    assert result.cheapest_single_total is None
    assert result.single_chain_absolute_saving is None
    assert all(total.extra_cost_vs_cheapest is None for total in result.single_chain_totals)
    assert result.mixed_store_total == pytest.approx(13.00)
    assert result.mixed_vs_cheapest_single_absolute_saving is None


@pytest.mark.anyio
async def test_compare_basket_prices_merges_duplicate_item_codes(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(
                101,
                "חלב",
                {
                    SHUFERSAL: Decimal("5.00"),
                    RAMI_LEVY: Decimal("4.00"),
                    VICTORY: Decimal("6.00"),
                },
            )
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[
            BasketItemInput(item_code=101, quantity=1),
            BasketItemInput(item_code=101, quantity=2),
        ],
    )

    assert result.requested_lines == 1
    assert result.lines[0].quantity == 3
    assert result.cheapest_single_total == pytest.approx(12.00)


@pytest.mark.anyio
async def test_compare_basket_prices_covers_every_chain_and_orders_by_total(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(
                101,
                "חלב",
                {
                    SHUFERSAL: Decimal("7.00"),
                    YOCHANANOF: Decimal("6.00"),
                    OSHER_AD: Decimal("6.50"),
                },
            )
            + basket_rows(
                202,
                "לחם",
                {
                    SHUFERSAL: Decimal("8.00"),
                    YOCHANANOF: Decimal("7.50"),
                },
            )
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[
            BasketItemInput(item_code=101, quantity=1),
            BasketItemInput(item_code=202, quantity=1),
        ],
    )

    # Complete chains cheapest first, then partial ones; chains pricing no
    # line (Rami Levy, Victory, ...) are left out.
    assert result.chains_compared == ["Yochananof", "Shufersal", "Osher Ad"]
    assert [total.chain for total in result.single_chain_totals] == [
        "Yochananof",
        "Shufersal",
        "Osher Ad",
    ]
    assert [price.chain for price in result.lines[0].line_totals] == [
        "Yochananof",
        "Shufersal",
        "Osher Ad",
    ]
    assert result.cheapest_single_chains == ["Yochananof"]
    assert result.cheapest_single_total == pytest.approx(13.50)
    assert result.single_chain_absolute_saving == pytest.approx(1.50)
    by_chain = {total.chain: total for total in result.single_chain_totals}
    assert by_chain["Osher Ad"].is_complete is False
    assert by_chain["Osher Ad"].missing_item_codes == [202]


@pytest.mark.anyio
async def test_compare_basket_prices_asks_again_on_empty_items(toolset) -> None:
    database = FakeGroceryDatabase()

    with pytest.raises(ModelRetry, match="items was empty"):
        await call(toolset, "compare_basket_prices", database, items=[])


@pytest.mark.anyio
async def test_compare_basket_prices_keeps_the_models_short_names(toolset) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(
                101,
                'חלב תנובה 3% שומן 2 ליטר עד"ח',
                {SHUFERSAL: Decimal("7.50"), RAMI_LEVY: Decimal("6.90")},
            )
            + basket_rows(
                202,
                "לחם אחיד כהה פרוס 750 גרם.",
                {SHUFERSAL: Decimal("8.00"), RAMI_LEVY: Decimal("7.50")},
            )
            + basket_rows(
                303,
                "ביצים 18 יח M",
                {SHUFERSAL: Decimal("19.90"), RAMI_LEVY: Decimal("19.60")},
            )
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[
            BasketItemInput(item_code=101, quantity=1, label="  Tnuva milk 3%, 2 L "),
            BasketItemInput(item_code=202, quantity=1),
            BasketItemInput(item_code=101, quantity=1, label="Milk again"),
            BasketItemInput(item_code=303, quantity=1, label="x" * 100),
        ],
    )

    names = {line.item_code: line.display_name for line in result.lines}
    assert names[101] == "Tnuva milk 3%, 2 L"  # trimmed; the first label wins
    assert names[202] is None
    assert names[303] == "x" * 60
    assert result.lines[0].quantity == 2


@pytest.mark.anyio
async def test_compare_basket_prices_without_labels_leaves_display_name_empty(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(
                101, "חלב", {SHUFERSAL: Decimal("7.50"), RAMI_LEVY: Decimal("6.90")}
            )
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[BasketItemInput(item_code=101)],
    )

    assert result.lines[0].display_name is None


class SequencedSearchDatabase(FakeGroceryDatabase):
    """Answers each product search with the next batch of rows, in order."""

    def __init__(self, batches: list[list[tuple]]) -> None:
        super().__init__()
        self.batches = batches

    async def fetch_all(self, sql: str, params: tuple = (), **options) -> list[tuple]:
        self.executed.append((sql, tuple(params)))
        return self.batches.pop(0) if self.batches else []


@pytest.mark.anyio
async def test_find_products_broadens_past_matches_no_other_chain_sells(
    toolset,
) -> None:
    one_chain_only = [(7290015229067, "12 ביצים M 12 יחידות", "כללי", False, None)]
    comparable = [(7290000000018, "ביצים L 12 יח", "תנובה", True, 11)]
    database = SequencedSearchDatabase([one_chain_only, comparable])

    result = await call(toolset, "find_products", database, name_query="12 ביצים")

    assert [match.item_code for match in result.matches] == [7290000000018]
    assert len(database.executed) == 2


@pytest.mark.anyio
async def test_find_products_returns_first_matches_when_none_are_comparable(
    toolset,
) -> None:
    one_chain_only = [(7290015229067, "12 ביצים M 12 יחידות", "כללי", False, None)]
    database = SequencedSearchDatabase([one_chain_only])

    result = await call(toolset, "find_products", database, name_query="12 ביצים")

    assert [match.item_code for match in result.matches] == [7290015229067]


@pytest.mark.anyio
async def test_compare_basket_prices_names_unpriced_items_and_chains_without(
    toolset,
) -> None:
    database = FakeGroceryDatabase(
        rows={
            COMPARE_BASKET: basket_rows(
                101, "חלב", {SHUFERSAL: Decimal("7.50"), RAMI_LEVY: Decimal("6.90")}
            )
            + basket_rows(202, "לחם", {SHUFERSAL: Decimal("8.00"), RAMI_LEVY: None})
        }
    )

    result = await call(
        toolset,
        "compare_basket_prices",
        database,
        items=[
            BasketItemInput(item_code=101, label="Milk"),
            BasketItemInput(item_code=202, label="Bread"),
            BasketItemInput(item_code=999, label="12 eggs"),
            BasketItemInput(item_code=998),
        ],
    )

    assert result.missing_items == ["12 eggs", "998"]
    without = {line.item_code: line.chains_without for line in result.lines}
    assert without == {101: [], 202: ["Rami Levy"]}
    assert result.chain_names_he == {"Shufersal": "שופרסל", "Rami Levy": "רמי לוי"}


def test_every_chain_has_a_hebrew_name() -> None:
    from src.agent_platform.grocery.chains import CHAIN_PROFILES, HEBREW_CHAIN_NAMES

    assert len(HEBREW_CHAIN_NAMES) == len(CHAIN_PROFILES)
    assert all(re.fullmatch(r"[א-ת ]+", name) for name in HEBREW_CHAIN_NAMES.values())


@pytest.mark.anyio
async def test_compare_basket_prices_too_large_asks_the_user_instead_of_splitting(
    toolset,
) -> None:
    items = [BasketItemInput(item_code=code) for code in range(1, 32)]

    with pytest.raises(ModelRetry) as error:
        await call(toolset, "compare_basket_prices", FakeGroceryDatabase(), items=items)

    message = str(error.value)
    assert "30 products" in message
    assert "do not split" in message


@pytest.mark.parametrize(
    ("query", "name", "alone"),
    [
        ("חיתולים", "חיתולי לילה האגיס מידה 3", True),
        ("חיתולים", "חול חתולים קריסטל 3.8 ל", False),
        ("בננות", "בננה ציפס 200 גרם", True),
        ("בננות", "אטריות בינוניות 400 גרם", False),
        ("קוטג'", "קוטג 5% 250 גרם", True),
        ("קוטג", "קוטג' תנובה 9%", True),
    ],
)
def test_ranking_knows_plurals_and_optional_quote_marks(query: str, name: str, alone: bool) -> None:
    word_regex, _, _ = search_rank_patterns([f"%{query}%"])

    assert bool(re.search(word_regex, name)) is alone


def test_match_patterns_shorten_plurals_only_when_enough_letters_remain() -> None:
    assert match_patterns(["%חיתולים%", "%3%"]) == ["%חיתול%", "%3%"]
    assert match_patterns(["%מלפפונים%"]) == ["%מלפפו_%"]
    # "ביצ" without י would find onions, "בצל".
    assert match_patterns(["%ביצים%", "%חלב%"]) == ["%ביצים%", "%חלב%"]


def test_an_english_query_is_searched_in_hebrew_first() -> None:
    assert iter_search_patterns("milk")[:2] == [["%חלב%"], ["%milk%"]]
    assert iter_search_patterns("olive oil")[0] == ["%שמן%", "%זית%"]


def test_a_generic_word_is_dropped_only_next_to_two_others() -> None:
    assert ["%פלמוליב%", "%לימון%", "%כלים%"] in iter_search_patterns("Palmolive lemon dish soap")
    assert ["%כלים%"] not in iter_search_patterns("dish soap")


@pytest.mark.anyio
async def test_web_search_fills_the_list_and_ends_with_english_names() -> None:
    class Database(FakeGroceryDatabase):
        async def fetch_all(self, sql: str, params=()) -> list:
            self.executed.append((sql, tuple(params)))
            if "item_name_en ~*" in sql:
                return [(1,), (3,)]
            return [(1,), (2,)] if params[0] == ["%חלב%"] else []

    database = Database(rows={})

    assert await search_products_with_prices(database, "milk", 30) == [(1,), (2,), (3,)]
    assert database.executed[-1][1] == ([r"\mmilk"], 30)
