"""Unit tests for basket comparison post-check invariants."""

from dataclasses import replace

import pytest

from src.agent_platform.grocery.basket_validation import (
    ensure_basket_comparison_valid,
    validate_basket_comparison,
    validate_chain_completeness,
    validate_chain_totals,
    validate_counts,
    validate_line_totals,
    validate_mixed_store_total,
    validate_savings,
)
from src.agent_platform.grocery.records import (
    BasketComparison,
    BasketLineComparison,
    ChainBasketTotal,
    ChainPrice,
)


def make_result(
    unit: float | None,
    line_total: float | None,
    qty: float = 2.0,
    chain: str = "Shufersal",
) -> BasketComparison:
    """Build a minimal BasketComparison with one line and one chain."""

    line = BasketLineComparison(
        item_code=101,
        item_name="milk",
        item_name_en="Milk",
        quantity=qty,
        unit_prices=[ChainPrice(chain=chain, price=unit)],
        line_totals=[ChainPrice(chain=chain, price=line_total)],
        cheapest_chains=[chain] if line_total is not None else [],
        cheapest_line_total=line_total,
    )
    return BasketComparison(
        requested_lines=1,
        compared_lines=1,
        missing_item_codes=[],
        lines=[line],
        single_chain_totals=[],
        cheapest_single_chains=[],
        cheapest_single_total=None,
        most_expensive_single_total=None,
        single_chain_absolute_saving=None,
        single_chain_percent_saving=None,
        mixed_store_total=None,
    )


def make_chain_result(
    line_prices: list[float | None],
    reported_total: float | None,
    chain: str = "Rami Levy",
) -> BasketComparison:
    """Build a basket where one chain has several line totals to sum."""

    lines = [
        BasketLineComparison(
            item_code=100 + index,
            item_name=f"item-{index}",
            item_name_en=None,
            quantity=1.0,
            unit_prices=[ChainPrice(chain=chain, price=price)],
            line_totals=[ChainPrice(chain=chain, price=price)],
            cheapest_chains=[chain] if price is not None else [],
            cheapest_line_total=price,
        )
        for index, price in enumerate(line_prices, start=1)
    ]
    priced = sum(1 for price in line_prices if price is not None)
    missing = [
        line.item_code
        for line, price in zip(lines, line_prices, strict=True)
        if price is None
    ]
    mixed_parts = [price for price in line_prices if price is not None]
    mixed_total = round(sum(mixed_parts), 2) if mixed_parts else None
    is_complete = priced == len(lines) and len(lines) > 0
    return BasketComparison(
        requested_lines=len(lines),
        compared_lines=len(lines),
        missing_item_codes=[],
        lines=lines,
        single_chain_totals=[
            ChainBasketTotal(
                chain=chain,
                total=reported_total,
                priced_lines=priced,
                missing_item_codes=missing,
                is_complete=is_complete,
                extra_cost_vs_cheapest=(
                    0.0
                    if reported_total is not None and is_complete
                    else None
                ),
            )
        ],
        cheapest_single_chains=[chain] if is_complete else [],
        cheapest_single_total=reported_total if is_complete else None,
        most_expensive_single_total=reported_total if is_complete else None,
        single_chain_absolute_saving=(
            0.0 if is_complete and reported_total is not None else None
        ),
        single_chain_percent_saving=(
            0.0 if is_complete and reported_total is not None else None
        ),
        mixed_store_total=mixed_total,
        mixed_vs_cheapest_single_absolute_saving=(
            0.0 if is_complete and mixed_total is not None else None
        ),
        mixed_vs_cheapest_single_percent_saving=(
            0.0 if is_complete and mixed_total is not None else None
        ),
    )


def make_two_chain_complete_basket() -> BasketComparison:
    """Two complete chains so savings math has a real spread."""

    lines = [
        BasketLineComparison(
            item_code=101,
            item_name="milk",
            item_name_en=None,
            quantity=2.0,
            unit_prices=[
                ChainPrice(chain="Shufersal", price=7.50),
                ChainPrice(chain="Rami Levy", price=6.90),
            ],
            line_totals=[
                ChainPrice(chain="Shufersal", price=15.00),
                ChainPrice(chain="Rami Levy", price=13.80),
            ],
            cheapest_chains=["Rami Levy"],
            cheapest_line_total=13.80,
        ),
        BasketLineComparison(
            item_code=202,
            item_name="bread",
            item_name_en=None,
            quantity=1.0,
            unit_prices=[
                ChainPrice(chain="Shufersal", price=8.00),
                ChainPrice(chain="Rami Levy", price=7.50),
            ],
            line_totals=[
                ChainPrice(chain="Shufersal", price=8.00),
                ChainPrice(chain="Rami Levy", price=7.50),
            ],
            cheapest_chains=["Rami Levy"],
            cheapest_line_total=7.50,
        ),
    ]
    return BasketComparison(
        requested_lines=2,
        compared_lines=2,
        missing_item_codes=[],
        lines=lines,
        single_chain_totals=[
            ChainBasketTotal(
                chain="Rami Levy",
                total=21.30,
                priced_lines=2,
                missing_item_codes=[],
                is_complete=True,
                extra_cost_vs_cheapest=0.0,
            ),
            ChainBasketTotal(
                chain="Shufersal",
                total=23.00,
                priced_lines=2,
                missing_item_codes=[],
                is_complete=True,
                extra_cost_vs_cheapest=1.70,
            ),
        ],
        cheapest_single_chains=["Rami Levy"],
        cheapest_single_total=21.30,
        most_expensive_single_total=23.00,
        single_chain_absolute_saving=1.70,
        single_chain_percent_saving=7.4,
        mixed_store_total=21.30,
        mixed_vs_cheapest_single_absolute_saving=0.0,
        mixed_vs_cheapest_single_percent_saving=0.0,
    )


def test_validate_line_totals_passes_when_math_matches() -> None:
    result = make_result(unit=5.0, line_total=10.0, qty=2.0)

    assert validate_line_totals(result) == []


def test_validate_line_totals_flags_wrong_arithmetic() -> None:
    result = make_result(unit=5.0, line_total=9.99, qty=2.0)

    findings = validate_line_totals(result)

    assert len(findings) == 1
    assert findings[0].code == "line_total_mismatch"
    assert findings[0].severity == "error"
    assert "101" in findings[0].message
    assert "Shufersal" in findings[0].message


def test_validate_line_totals_flags_null_mismatch() -> None:
    result = make_result(unit=5.0, line_total=None, qty=2.0)

    findings = validate_line_totals(result)

    assert len(findings) == 1
    assert findings[0].code == "line_total_null_mismatch"
    assert findings[0].severity == "error"


def test_validate_chain_totals_passes_when_sum_matches() -> None:
    result = make_chain_result(line_prices=[6.90, 7.50], reported_total=14.40)

    assert validate_chain_totals(result) == []


def test_validate_chain_totals_flags_wrong_sum() -> None:
    result = make_chain_result(line_prices=[6.90, 7.50], reported_total=14.00)

    findings = validate_chain_totals(result)

    assert len(findings) == 1
    assert findings[0].code == "chain_total_mismatch"
    assert findings[0].severity == "error"
    assert "Rami Levy" in findings[0].message


def test_validate_chain_totals_treats_all_missing_as_none() -> None:
    result = make_chain_result(line_prices=[None, None], reported_total=None)

    assert validate_chain_totals(result) == []


def test_validate_chain_totals_excludes_null_line_prices_from_sum() -> None:
    # Only the priced line (5.00) should count; missing must not become ₪0.
    result = make_chain_result(line_prices=[5.00, None], reported_total=5.00)

    assert validate_chain_totals(result) == []


def test_validate_chain_completeness_passes_for_partial_basket() -> None:
    result = make_chain_result(line_prices=[5.00, None], reported_total=5.00)

    assert validate_chain_completeness(result) == []


def test_validate_chain_completeness_flags_false_complete() -> None:
    result = make_chain_result(line_prices=[5.00, None], reported_total=5.00)
    broken = replace(
        result,
        single_chain_totals=[
            replace(result.single_chain_totals[0], is_complete=True)
        ],
    )

    findings = validate_chain_completeness(broken)

    assert any(f.code == "chain_is_complete_mismatch" for f in findings)


def test_validate_counts_flags_requested_mismatch() -> None:
    result = replace(
        make_result(unit=5.0, line_total=10.0),
        requested_lines=3,
        missing_item_codes=[999],
    )

    findings = validate_counts(result)

    assert any(f.code == "requested_lines_mismatch" for f in findings)


def test_validate_mixed_store_total_flags_wrong_sum() -> None:
    result = replace(make_two_chain_complete_basket(), mixed_store_total=20.00)

    findings = validate_mixed_store_total(result)

    assert len(findings) == 1
    assert findings[0].code == "mixed_store_total_mismatch"


def test_validate_savings_passes_on_complete_two_chain_basket() -> None:
    result = make_two_chain_complete_basket()

    assert validate_savings(result) == []


def test_validate_savings_flags_wrong_absolute_saving() -> None:
    result = replace(
        make_two_chain_complete_basket(),
        single_chain_absolute_saving=9.99,
    )

    findings = validate_savings(result)

    assert any(
        f.code == "single_chain_absolute_saving_mismatch" for f in findings
    )


def test_validate_basket_comparison_ok_on_valid_result() -> None:
    report = validate_basket_comparison(make_two_chain_complete_basket())

    assert report.ok
    assert report.findings == []


def test_validate_basket_comparison_not_ok_on_corrupt_total() -> None:
    result = replace(
        make_two_chain_complete_basket(),
        single_chain_totals=[
            replace(
                make_two_chain_complete_basket().single_chain_totals[0],
                total=99.00,
            ),
            make_two_chain_complete_basket().single_chain_totals[1],
        ],
    )

    report = validate_basket_comparison(result)

    assert not report.ok
    assert any(f.code == "chain_total_mismatch" for f in report.findings)


def test_ensure_basket_comparison_valid_returns_ok_result() -> None:
    result = make_two_chain_complete_basket()

    assert ensure_basket_comparison_valid(result) is result


def test_ensure_basket_comparison_valid_raises_on_corrupt_total() -> None:
    result = replace(
        make_two_chain_complete_basket(),
        single_chain_totals=[
            replace(
                make_two_chain_complete_basket().single_chain_totals[0],
                total=99.00,
            ),
            make_two_chain_complete_basket().single_chain_totals[1],
        ],
    )

    with pytest.raises(ValueError, match="Basket comparison failed validation"):
        ensure_basket_comparison_valid(result)
