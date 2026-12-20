"""Deterministic basket totals from comparable chain prices.

Quantity × price and single-chain vs mixed-store totals are computed here so
the model narrates tool output instead of inventing arithmetic. Prices come
from `grocery.chain_prices`, so every loaded chain takes part.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from src.agent_platform.grocery.chains import (
    CHAIN_PROFILES,
    HEBREW_CHAIN_NAMES,
    profile_for_chain_id,
)
from src.agent_platform.grocery.records import (
    PRICE_PRECISION,
    BasketComparison,
    BasketLineComparison,
    ChainBasketTotal,
    ChainPrice,
    percent,
)
from src.agent_platform.grocery.typical_basket import english_name_for_item_code

BASKET_NOTE = (
    "Basket uses exact barcode matches from grocery.price_comparison, priced "
    "at every chain in grocery.chain_prices. Prices are per-chain medians. "
    "Only chains that price at least one line are listed, in "
    "chains_compared order (complete chains cheapest first). Rank one-store "
    "shops only when is_complete=true; with no complete chain there is no "
    "cheapest one-store shop, and with only one complete chain there is no "
    "one-store saving (both are null, not ₪0). extra_cost_vs_cheapest is null "
    "for incomplete chains. Incomplete chains may show a partial "
    "total for priced lines only — never treat missing/NULL as ₪0 and never "
    "call a partial total the full basket. mixed_store_total picks the "
    "cheapest available chain per line and may require shopping at more than "
    "one supermarket."
)


@dataclass(frozen=True)
class BasketLineRequest:
    """One requested basket line after validation and duplicate merging."""

    item_code: int
    quantity: float


@dataclass(frozen=True)
class BasketPriceRow:
    """One comparable barcode: its Hebrew name and each chain's median price."""

    item_name: str | None
    chain_prices: dict[int, float]


def merge_basket_requests(
    items: Sequence[tuple[int, float]],
) -> list[BasketLineRequest]:
    """Merge duplicate barcodes by summing quantities, preserving first-seen order."""

    merged: dict[int, float] = {}
    order: list[int] = []
    for item_code, quantity in items:
        if item_code not in merged:
            order.append(item_code)
            merged[item_code] = quantity
        else:
            merged[item_code] = round(merged[item_code] + quantity, 6)
    return [
        BasketLineRequest(item_code=item_code, quantity=merged[item_code])
        for item_code in order
    ]


def group_basket_price_rows(rows: Iterable[tuple]) -> dict[int, BasketPriceRow]:
    """Group `COMPARE_BASKET_PRICES_SQL` rows by barcode.

    Each row is `(item_code, item_name, manufacturer, chain_id, median_price)`.
    Rows with a NULL price are dropped, so a chain is either priced or absent.
    """

    grouped: dict[int, BasketPriceRow] = {}
    for item_code, item_name, _manufacturer, chain_id, price in rows:
        entry = grouped.setdefault(
            item_code, BasketPriceRow(item_name=item_name, chain_prices={})
        )
        if price is not None:
            entry.chain_prices[int(chain_id)] = round(float(price), PRICE_PRECISION)
    return grouped


def chain_display_name(chain_id: int) -> str:
    """Display name of a chain id (the id itself if the chain is unknown)."""

    profile = profile_for_chain_id(chain_id)
    return profile.display_name if profile else str(chain_id)


def _line_total(unit_price: float | None, quantity: float) -> float | None:
    if unit_price is None:
        return None
    return round(unit_price * quantity, PRICE_PRECISION)


def _ordered_basket_chains(
    priced: Sequence[tuple[BasketLineRequest, BasketPriceRow]],
) -> list[int]:
    """Chains pricing at least one line: complete cheapest first, then partial.

    Partial chains are ordered by how many lines they price (most first), then
    by their partial total, so the strongest alternatives come first.
    """

    known_order = [profile.chain_id for profile in CHAIN_PROFILES]
    present = {chain_id for _, row in priced for chain_id in row.chain_prices}
    extras = sorted(present.difference(known_order))
    candidates = [chain_id for chain_id in known_order if chain_id in present] + extras

    def sort_key(chain_id: int) -> tuple[int, int, float]:
        totals = [
            _line_total(row.chain_prices[chain_id], request.quantity) or 0.0
            for request, row in priced
            if chain_id in row.chain_prices
        ]
        complete = len(totals) == len(priced)
        return (0 if complete else 1, -len(totals), round(sum(totals), PRICE_PRECISION))

    return sorted(candidates, key=sort_key)


def build_basket_comparison(
    requests: Sequence[BasketLineRequest],
    price_rows: Mapping[int, BasketPriceRow],
) -> BasketComparison:
    """Build basket totals from requested lines and grouped chain prices."""

    missing_item_codes: list[int] = []
    priced: list[tuple[BasketLineRequest, BasketPriceRow]] = []
    for request in requests:
        row = price_rows.get(request.item_code)
        if row is None or not row.chain_prices:
            missing_item_codes.append(request.item_code)
        else:
            priced.append((request, row))

    chain_ids = _ordered_basket_chains(priced)
    chain_names = {chain_id: chain_display_name(chain_id) for chain_id in chain_ids}

    lines: list[BasketLineComparison] = []
    for request, row in priced:
        unit_prices = [
            ChainPrice(chain=chain_names[chain_id], price=row.chain_prices.get(chain_id))
            for chain_id in chain_ids
        ]
        line_totals = [
            ChainPrice(
                chain=price.chain,
                price=_line_total(price.price, request.quantity),
            )
            for price in unit_prices
        ]
        priced_totals = [
            total.price for total in line_totals if total.price is not None
        ]
        cheapest_line_total = min(priced_totals) if priced_totals else None
        cheapest_chains = [
            total.chain
            for total in line_totals
            if total.price is not None and total.price == cheapest_line_total
        ]
        most_expensive_line_total = max(priced_totals) if priced_totals else None
        most_expensive_chains = [
            total.chain
            for total in line_totals
            if total.price is not None and total.price == most_expensive_line_total
        ]
        lines.append(
            BasketLineComparison(
                item_code=request.item_code,
                item_name=row.item_name,
                item_name_en=english_name_for_item_code(request.item_code),
                quantity=request.quantity,
                unit_prices=unit_prices,
                line_totals=line_totals,
                cheapest_chains=cheapest_chains,
                cheapest_line_total=cheapest_line_total,
                most_expensive_chains=most_expensive_chains,
                most_expensive_line_total=most_expensive_line_total,
                chains_without=[
                    total.chain for total in line_totals if total.price is None
                ],
            )
        )

    single_chain_totals: list[ChainBasketTotal] = []
    for chain_id in chain_ids:
        chain_name = chain_names[chain_id]
        missing_for_chain: list[int] = []
        running = 0.0
        priced_lines = 0
        for line in lines:
            line_price = next(
                total.price
                for total in line.line_totals
                if total.chain == chain_name
            )
            if line_price is None:
                missing_for_chain.append(line.item_code)
                continue
            running += line_price
            priced_lines += 1
        single_chain_totals.append(
            ChainBasketTotal(
                chain=chain_name,
                total=round(running, PRICE_PRECISION) if priced_lines else None,
                priced_lines=priced_lines,
                missing_item_codes=missing_for_chain,
                is_complete=priced_lines == len(lines) and len(lines) > 0,
            )
        )

    # Only complete one-store baskets can be ranked against each other: a
    # partial total leaves out lines and is not a price for the whole shop.
    # With no complete chain there is no winner; with one there is a winner
    # but nothing to save against, so the saving stays None (never ₪0).
    complete = [
        total
        for total in single_chain_totals
        if total.is_complete and total.total is not None
    ]
    complete_totals = [total.total for total in complete]
    cheapest_single_total = min(complete_totals) if complete_totals else None
    most_expensive_single_total = (
        max(complete_totals) if len(complete_totals) >= 2 else None
    )
    cheapest_single_chains = [
        total.chain for total in complete if total.total == cheapest_single_total
    ]

    single_saving = None
    single_percent = None
    if (
        cheapest_single_total is not None
        and most_expensive_single_total is not None
    ):
        single_saving = round(
            most_expensive_single_total - cheapest_single_total, PRICE_PRECISION
        )
        single_percent = percent(single_saving, most_expensive_single_total)

    single_chain_totals = [
        ChainBasketTotal(
            chain=total.chain,
            total=total.total,
            priced_lines=total.priced_lines,
            missing_item_codes=total.missing_item_codes,
            is_complete=total.is_complete,
            extra_cost_vs_cheapest=(
                round(total.total - cheapest_single_total, PRICE_PRECISION)
                if total.is_complete
                and total.total is not None
                and cheapest_single_total is not None
                else None
            ),
        )
        for total in single_chain_totals
    ]

    # Each line's price at the recommended chain (the first cheapest complete
    # chain), so an answer table can show "price at Rami Levy" per product
    # without looking it up among every chain's prices.
    if cheapest_single_chains:
        recommended = cheapest_single_chains[0]
        lines = [
            replace(
                line,
                price_at_cheapest_chain=next(
                    (t.price for t in line.line_totals if t.chain == recommended),
                    None,
                ),
            )
            for line in lines
        ]

    mixed_parts = [
        line.cheapest_line_total
        for line in lines
        if line.cheapest_line_total is not None
    ]
    mixed_store_total = (
        round(sum(mixed_parts), PRICE_PRECISION) if mixed_parts else None
    )
    mixed_vs_cheapest_saving = None
    mixed_vs_cheapest_percent = None
    if mixed_store_total is not None and cheapest_single_total is not None:
        mixed_vs_cheapest_saving = round(
            cheapest_single_total - mixed_store_total, PRICE_PRECISION
        )
        mixed_vs_cheapest_percent = percent(
            mixed_vs_cheapest_saving, cheapest_single_total
        )

    return BasketComparison(
        requested_lines=len(requests),
        compared_lines=len(lines),
        missing_item_codes=missing_item_codes,
        lines=lines,
        single_chain_totals=single_chain_totals,
        cheapest_single_chains=cheapest_single_chains,
        cheapest_single_total=cheapest_single_total,
        most_expensive_single_total=most_expensive_single_total,
        single_chain_absolute_saving=single_saving,
        single_chain_percent_saving=single_percent,
        mixed_store_total=mixed_store_total,
        mixed_vs_cheapest_single_absolute_saving=mixed_vs_cheapest_saving,
        mixed_vs_cheapest_single_percent_saving=mixed_vs_cheapest_percent,
        chains_compared=[chain_names[chain_id] for chain_id in chain_ids],
        complete_chain_count=sum(total.is_complete for total in single_chain_totals),
        missing_items=[str(item_code) for item_code in missing_item_codes],
        chain_names_he={
            chain_names[chain_id]: HEBREW_CHAIN_NAMES[chain_names[chain_id]]
            for chain_id in chain_ids
        },
        note=BASKET_NOTE,
    )
