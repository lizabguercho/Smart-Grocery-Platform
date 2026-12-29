"""The basket result reaches the chat page as data it can chart."""

from __future__ import annotations

from src.agent_platform.chat_service.streaming import CHARTED_TOOLS, chart_data
from src.agent_platform.grocery.records import (
    BasketComparison,
    BasketLineComparison,
    ChainBasketTotal,
    ChainPrice,
    ProductSearchResult,
)


def basket() -> BasketComparison:
    line = BasketLineComparison(
        item_code=101,
        item_name="חלב",
        item_name_en="Milk",
        quantity=1,
        unit_prices=[ChainPrice(chain="Rami Levy", price=6.9)],
        line_totals=[ChainPrice(chain="Rami Levy", price=6.9)],
        cheapest_chains=["Rami Levy"],
        cheapest_line_total=6.9,
    )
    return BasketComparison(
        requested_lines=1,
        compared_lines=1,
        missing_item_codes=[],
        lines=[line],
        single_chain_totals=[
            ChainBasketTotal(
                chain="Rami Levy",
                total=6.9,
                is_complete=True,
                priced_lines=1,
                missing_item_codes=[],
                extra_cost_vs_cheapest=0.0,
            )
        ],
        cheapest_single_chains=["Rami Levy"],
        cheapest_single_total=6.9,
        most_expensive_single_total=6.9,
        single_chain_absolute_saving=None,
        single_chain_percent_saving=None,
        mixed_store_total=6.9,
    )


def test_a_basket_result_becomes_chart_data() -> None:
    data = chart_data("compare_basket_prices", basket())

    assert data is not None
    assert data["cheapest_single_chains"] == ["Rami Levy"]
    assert data["single_chain_totals"][0]["total"] == 6.9
    assert data["lines"][0]["item_name"] == "חלב"


def test_other_tools_and_retries_get_no_chart_data() -> None:
    assert "find_products" not in CHARTED_TOOLS
    assert chart_data("find_products", ProductSearchResult(query="חלב", match_count=0)) is None
    assert chart_data("compare_basket_prices", "Basket is limited to 30 lines.") is None
