"""The grocery SQL tools exposed to the agent.

Each tool runs exactly one named statement from `queries.py` and returns a
dataclass. Tool docstrings are the descriptions the model sees, so they say
what the tool answers and when to reach for it.
"""

from __future__ import annotations

from decimal import Decimal

from pydantic_ai import FunctionToolset, ModelRetry, RunContext

from src.agent_platform.errors import DatabaseUnavailableError
from src.agent_platform.grocery import queries
from src.agent_platform.grocery.chains import (
    CHAIN_COUNT,
    CHAIN_PROFILES,
    ChainProfile,
    profile_for_chain_id,
)
from src.agent_platform.grocery.deps import AgentDeps
from src.agent_platform.grocery.records import (
    CLASSIFICATION_AVAILABLE_NOTE,
    MANY_CHAINS_THRESHOLD,
    NO_CLASSIFICATION_DATA_NOTE,
    PRICE_PRECISION,
    CategoryPriceRow,
    CategoryPriceSummary,
    ChainPrice,
    ChainWinCount,
    CheapestChainSummary,
    DatabaseOverview,
    ProductMatch,
    ProductPriceComparison,
    ProductSearchResult,
    percent,
)

DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 50
DEFAULT_CATEGORY_LIMIT = 20
MIN_CHAINS_FOR_COMPARISON = 2
MAX_CHAINS = CHAIN_COUNT

SEARCH_PATTERN_TEMPLATE = "%{term}%"
UNKNOWN_PRODUCT_MESSAGE = (
    "Item code {item_code} is not in grocery.price_comparison. Only products "
    "sold by at least two chains are comparable. Call find_products to get a "
    "valid item_code, and tell the user if the product is not comparable."
)
EMPTY_SEARCH_MESSAGE = (
    "name_query was empty. Pass the product name to search for, in Hebrew."
)
OVERVIEW_UNAVAILABLE_MESSAGE = "The analytical layer returned no overview row."
OVERVIEW_NOTE = (
    "Comparable products are those sold by at least two of the chains, matched "
    "on item_code (barcode). Prices are per-chain medians across that chain's "
    "stores, not a single store's shelf price."
)


def _to_float(value: Decimal | float | None) -> float | None:
    """Convert a numeric column to a float for the model, keeping None as None."""

    if value is None:
        return None
    return round(float(value), PRICE_PRECISION)


def _chain_name(chain_id: int) -> str:
    """Display name of a chain id from the database (the id itself if unknown)."""

    profile: ChainProfile | None = profile_for_chain_id(chain_id)
    return profile.display_name if profile else str(chain_id)


def _display_order(chain_id: int) -> int:
    profile = profile_for_chain_id(chain_id)
    return CHAIN_PROFILES.index(profile) if profile else len(CHAIN_PROFILES)


def build_grocery_toolset() -> FunctionToolset[AgentDeps]:
    """Build the read-only SQL toolset over the grocery analytical layer."""

    toolset = FunctionToolset[AgentDeps]()

    @toolset.tool
    async def find_products(
        ctx: RunContext[AgentDeps], name_query: str, limit: int = DEFAULT_SEARCH_LIMIT
    ) -> ProductSearchResult:
        """Search products by name and get their item_code (barcode).

        Use this first whenever the user names a product instead of giving a
        barcode. Product names are stored in Hebrew, so pass the Hebrew term
        when the user writes in Hebrew. Results that are comparable across
        chains are listed first.
        """

        term = name_query.strip()
        if not term:
            raise ModelRetry(EMPTY_SEARCH_MESSAGE)
        capped = max(1, min(limit, MAX_SEARCH_LIMIT))
        rows = await ctx.deps.database.fetch_all(
            queries.FIND_PRODUCTS_SQL,
            (SEARCH_PATTERN_TEMPLATE.format(term=term), capped),
        )
        matches = [
            ProductMatch(
                item_code=row[0],
                item_name=row[1],
                manufacturer=row[2],
                is_comparable=row[3],
            )
            for row in rows
        ]
        return ProductSearchResult(
            query=term, match_count=len(matches), matches=matches
        )

    @toolset.tool
    async def compare_product_prices(
        ctx: RunContext[AgentDeps], item_code: int
    ) -> ProductPriceComparison:
        """Compare one product's price across every chain that sells it.

        Takes an item_code (barcode) from find_products. Lists every chain
        (price None where the chain does not sell it), which chain or chains
        are cheapest, and how much is saved by buying at the cheapest rather
        than the most expensive chain.
        """

        rows = await ctx.deps.database.fetch_all(
            queries.COMPARE_PRODUCT_PRICES_SQL, (item_code,)
        )
        # A missing product is the model passing a bad argument, not a broken
        # database, so it is handed back as a retry the model can recover from
        # rather than an error that ends the run.
        priced = {row[3]: _to_float(row[4]) for row in rows if row[4] is not None}
        if not priced:
            raise ModelRetry(UNKNOWN_PRODUCT_MESSAGE.format(item_code=item_code))

        known_ids = [profile.chain_id for profile in CHAIN_PROFILES]
        extra_ids = sorted(chain_id for chain_id in priced if chain_id not in known_ids)
        prices = [
            ChainPrice(chain=_chain_name(chain_id), price=priced.get(chain_id))
            for chain_id in known_ids + extra_ids
        ]
        best_price = min(priced.values())
        worst_price = max(priced.values())
        cheapest_chains = [price.chain for price in prices if price.price == best_price]
        saving = round(worst_price - best_price, PRICE_PRECISION)

        first = rows[0]
        return ProductPriceComparison(
            item_code=first[0],
            item_name=first[1],
            manufacturer=first[2],
            prices=prices,
            cheapest_chains=cheapest_chains,
            cheapest_price=best_price,
            most_expensive_price=worst_price,
            absolute_saving=saving,
            percent_saving=percent(saving, worst_price),
            available_chain_count=len(priced),
        )

    @toolset.tool
    async def cheapest_chain_summary(
        ctx: RunContext[AgentDeps], minimum_chains: int = MIN_CHAINS_FOR_COMPARISON
    ) -> CheapestChainSummary:
        """Count how often each chain has the lowest price overall.

        Answers "which supermarket is cheapest most often". Chains sell
        different numbers of comparable products, so compare them by
        win_rate_percent (cheapest or tied, out of the products that chain
        sells), not by raw counts. Ties are reported separately rather than
        being awarded to one chain. Pass a higher minimum_chains (3 or more)
        to keep only products many chains sell, which reduces availability
        bias.
        """

        floor = max(MIN_CHAINS_FOR_COMPARISON, min(minimum_chains, MAX_CHAINS))
        rows = await ctx.deps.database.fetch_all(
            queries.CHEAPEST_CHAIN_SUMMARY_SQL, (floor,)
        )
        products = rows[0][0] if rows else 0
        tied = rows[0][1] if rows else 0
        chains = [
            ChainWinCount(
                chain=_chain_name(row[2]),
                products_priced=row[3],
                outright_wins=row[4],
                best_or_tied=row[5],
                outright_win_share_percent=percent(row[4], products),
                win_rate_percent=percent(row[5], row[3]),
            )
            for row in sorted(rows, key=lambda row: _display_order(row[2]))
        ]
        return CheapestChainSummary(
            products_considered=products,
            minimum_chains=floor,
            chains=chains,
            tied_products=tied,
            tied_share_percent=percent(tied, products),
        )

    @toolset.tool
    async def category_price_summary(
        ctx: RunContext[AgentDeps], category: str | None = None
    ) -> CategoryPriceSummary:
        """Compare chain competitiveness within product categories.

        Answers "which chain is cheapest for dairy / snacks / beverages".
        Pass a category name to focus on one, or omit it for every category.
        Category labels are still being populated, so check the returned note
        before drawing conclusions.
        """

        rows = await ctx.deps.database.fetch_all(
            queries.CATEGORY_PRICE_SUMMARY_SQL,
            (category, category, DEFAULT_CATEGORY_LIMIT),
        )
        # One row per category and winning chain; categories keep the SQL order.
        by_category: dict[str, CategoryPriceRow] = {}
        for name, products, average, chain_id, best_or_tied in rows:
            row = by_category.setdefault(
                name,
                CategoryPriceRow(
                    category=name,
                    products=products,
                    chain_best_or_tied={p.display_name: 0 for p in CHAIN_PROFILES},
                    average_cheapest_price=_to_float(average),
                ),
            )
            if chain_id is not None:
                row.chain_best_or_tied[_chain_name(chain_id)] = best_or_tied
        summary_rows = list(by_category.values())
        classified = sum(row.products for row in summary_rows)
        return CategoryPriceSummary(
            classified_products=classified,
            requested_category=category,
            note=(
                CLASSIFICATION_AVAILABLE_NOTE
                if summary_rows
                else NO_CLASSIFICATION_DATA_NOTE
            ),
            rows=summary_rows,
        )

    @toolset.tool
    async def database_overview(ctx: RunContext[AgentDeps]) -> DatabaseOverview:
        """Report what the analytical layer currently contains.

        Use this to orient before answering a broad question, to check whether
        category data exists, or to state how many products a conclusion rests
        on.
        """

        row = await ctx.deps.database.fetch_one(
            queries.DATABASE_OVERVIEW_SQL, (MANY_CHAINS_THRESHOLD,)
        )
        if row is None:
            raise DatabaseUnavailableError(OVERVIEW_UNAVAILABLE_MESSAGE)
        category_rows = await ctx.deps.database.fetch_all(
            queries.AVAILABLE_CATEGORIES_SQL
        )
        return DatabaseOverview(
            products=row[0],
            comparable_products=row[1],
            products_in_many_chains=row[2],
            many_chains_threshold=MANY_CHAINS_THRESHOLD,
            classified_products=row[3],
            stores=row[4],
            chains=[profile.display_name for profile in CHAIN_PROFILES],
            available_categories=[category_row[0] for category_row in category_rows],
            note=OVERVIEW_NOTE,
        )

    return toolset
