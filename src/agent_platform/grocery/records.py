"""Results returned by the grocery tools.

These are dataclasses rather than dicts: they are internal records the process
already trusts, and pydantic-ai serializes them for the model. Every container
record carries the question it answers alongside the numbers, so the model
never has to guess what a bare list meant.
"""

from __future__ import annotations

from dataclasses import dataclass, field

PERCENT_PRECISION = 1
PRICE_PRECISION = 2
# "Sold by many chains" in the overviews: at least this many chains price it.
MANY_CHAINS_THRESHOLD = 3

NO_CLASSIFICATION_DATA_NOTE = (
    "grocery.product_classification is empty, so no category-level answer is "
    "possible yet. Product categorization is still in progress; say so instead "
    "of inferring categories from product names."
)
CLASSIFICATION_AVAILABLE_NOTE = (
    "Category labels come from grocery.product_classification and cover only "
    "part of the comparable set."
)


def percent(part: float, whole: float) -> float:
    """Return `part` as a percentage of `whole`, or 0.0 when `whole` is zero."""

    if not whole:
        return 0.0
    return round(part / whole * 100, PERCENT_PRECISION)


@dataclass(frozen=True)
class ProductMatch:
    """A product found by name search."""

    item_code: int
    item_name: str
    manufacturer: str | None
    is_comparable: bool
    # Chains that price this barcode; None when it is not comparable.
    chain_count: int | None = None


@dataclass(frozen=True)
class ProductSearchResult:
    """Products whose name matches a search term."""

    query: str
    match_count: int
    matches: list[ProductMatch] = field(default_factory=list)


@dataclass(frozen=True)
class ChainPrice:
    """One chain's price for a product, or None where the chain lacks it."""

    chain: str
    price: float | None


@dataclass(frozen=True)
class ProductPriceComparison:
    """Cross-chain prices for a single product."""

    item_code: int
    item_name: str | None
    manufacturer: str | None
    prices: list[ChainPrice]
    cheapest_chains: list[str]
    cheapest_price: float
    most_expensive_price: float
    absolute_saving: float
    percent_saving: float
    available_chain_count: int


@dataclass(frozen=True)
class ChainWinCount:
    """How often one chain has the lowest price.

    `products_priced` is how many of the considered products this chain sells.
    `win_rate_percent` (best or tied over products priced) is the fair figure
    to compare chains by: a chain that sells few comparable products cannot
    win many in absolute terms.
    """

    chain: str
    products_priced: int
    outright_wins: int
    best_or_tied: int
    outright_win_share_percent: float
    win_rate_percent: float


@dataclass(frozen=True)
class CheapestChainSummary:
    """How often each chain is cheapest across the comparable set.

    `outright_wins` counts products where the chain is strictly cheaper than
    every other chain stocking it. `best_or_tied` also counts ties, so the
    `best_or_tied` figures sum to more than `products_considered`.
    """

    products_considered: int
    minimum_chains: int
    chains: list[ChainWinCount]
    tied_products: int
    tied_share_percent: float


@dataclass(frozen=True)
class CategoryPriceRow:
    """Per-category competitiveness for one category."""

    category: str
    products: int
    chain_best_or_tied: dict[str, int]
    average_cheapest_price: float | None


@dataclass(frozen=True)
class CategoryPriceSummary:
    """Category-level price competitiveness, with its data caveat attached."""

    classified_products: int
    requested_category: str | None
    note: str
    rows: list[CategoryPriceRow] = field(default_factory=list)


@dataclass(frozen=True)
class DatabaseOverview:
    """What the analytical layer currently holds."""

    products: int
    comparable_products: int
    products_in_many_chains: int
    many_chains_threshold: int
    classified_products: int
    stores: int
    chains: list[str]
    available_categories: list[str]
    note: str


@dataclass(frozen=True)
class BasketLineComparison:
    """One basket line with unit prices and quantity-adjusted line totals."""

    item_code: int
    item_name: str | None
    item_name_en: str | None
    quantity: float
    unit_prices: list[ChainPrice]
    line_totals: list[ChainPrice]
    cheapest_chains: list[str]
    cheapest_line_total: float | None
    # The other end of the line, for a one-row-per-product answer table.
    most_expensive_chains: list[str] = field(default_factory=list)
    most_expensive_line_total: float | None = None
    # This line's price at the cheapest complete chain (the basket's
    # recommended shop); None when no chain prices every line.
    price_at_cheapest_chain: float | None = None
    # The short name the model gave this line (`label`), in the answer's
    # language; the chat page shows it in the basket chart.
    display_name: str | None = None
    # Chains in `chains_compared` with no price for this line, so an answer
    # can say who doesn't sell it without reading every chain's price.
    chains_without: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ChainBasketTotal:
    """Single-chain basket total, with gaps called out."""

    chain: str
    total: float | None
    priced_lines: int
    missing_item_codes: list[int]
    is_complete: bool
    extra_cost_vs_cheapest: float | None = None


@dataclass(frozen=True)
class BasketComparison:
    """Cross-chain totals for a multi-product basket.

    `chains_compared` lists every chain that prices at least one basket line,
    in the same order as `single_chain_totals` (complete chains cheapest
    first, then partial chains by how many lines they price). Chains pricing
    none of the lines are left out of the result entirely.

    `single_chain_totals` assume buying every priced line at one supermarket.
    `mixed_store_total` picks the cheapest available chain per line.
    Lines absent from `price_comparison` are listed in `missing_item_codes`
    and never enter either total.

    `single_chain_absolute_saving` / `single_chain_percent_saving` are the
    total savings of the cheapest complete one-store shop versus the most
    expensive complete one-store shop.
    """

    requested_lines: int
    compared_lines: int
    missing_item_codes: list[int]
    lines: list[BasketLineComparison]
    single_chain_totals: list[ChainBasketTotal]
    cheapest_single_chains: list[str]
    cheapest_single_total: float | None
    most_expensive_single_total: float | None
    single_chain_absolute_saving: float | None
    single_chain_percent_saving: float | None
    mixed_store_total: float | None
    mixed_vs_cheapest_single_absolute_saving: float | None = None
    mixed_vs_cheapest_single_percent_saving: float | None = None
    chains_compared: list[str] = field(default_factory=list)
    # How many chains in `chains_compared` price every line ("9 of 11").
    complete_chain_count: int = 0
    # Requested products with no comparable price, by the model's `label`
    # (the barcode when no label was given). They are not in any total.
    missing_items: list[str] = field(default_factory=list)
    # Hebrew names of `chains_compared`, for Hebrew answers.
    chain_names_he: dict[str, str] = field(default_factory=dict)
    note: str = ""
