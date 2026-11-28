"""Read-only JSON routes for the web app, and the web app's static files.

The web app (`web/`, in Ezri's style) is served at `/`; the original analyst
chat UI stays at `/ui`. The routes below reuse the chat service's read-only
database pool, so the web app can never write either.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pydantic
from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.staticfiles import StaticFiles

from src.agent_platform.grocery.chains import CHAIN_PROFILES, profile_for_chain_id
from src.agent_platform.grocery.queries import (
    CHEAPEST_CHAIN_SUMMARY_SQL,
    DATABASE_OVERVIEW_SQL,
    LAST_REFRESH_SQL,
    SEARCH_PRODUCTS_WITH_PRICES_SQL,
)
from src.agent_platform.grocery.records import MANY_CHAINS_THRESHOLD

WEB_DIRECTORY = Path(__file__).resolve().parents[3] / "web"
OVERVIEW_PATH = "/api/overview"
PRODUCTS_PATH = "/api/products"
CHAINS_PATH = "/api/chains"

MIN_QUERY_LENGTH = 2
MAX_QUERY_LENGTH = 80
DEFAULT_SEARCH_LIMIT = 30
MAX_SEARCH_LIMIT = 100
# The overview's "who is cheapest" covers every comparable product (2+ chains);
# each chain is measured against the products it sells.
OVERVIEW_MIN_CHAINS = 2


class ChainInfo(pydantic.BaseModel):
    """A chain the web app can show: `slug` keys prices and colors."""

    slug: str
    name: str


class ChainWins(pydantic.BaseModel):
    """How often one chain is the cheapest among the comparable products it sells."""

    slug: str
    name: str
    products_priced: int
    outright: int
    best_or_tied: int


class Overview(pydantic.BaseModel):
    """Headline numbers for the web app's home page."""

    products: int
    comparable_products: int
    products_in_many_chains: int
    many_chains_threshold: int
    classified_products: int
    stores: int
    cheapest_products: int
    cheapest_tied: int
    cheapest: list[ChainWins]
    refreshed_at: datetime | None
    latest_extraction_date: date | None


class ChainPriceOut(pydantic.BaseModel):
    """One chain's representative (median store) price for a product."""

    chain: str
    price: float


class ProductPrices(pydantic.BaseModel):
    """One product and its price in each chain that sells it.

    `prices` is empty when only one chain sells the product (not comparable).
    """

    item_code: int
    item_name: str | None
    item_name_en: str | None
    manufacture_name: str | None
    prices: list[ChainPriceOut]
    best_price: float | None


def _slug(chain_id: int) -> str:
    profile = profile_for_chain_id(chain_id)
    return profile.slug if profile else str(chain_id)


def _name(chain_id: int) -> str:
    profile = profile_for_chain_id(chain_id)
    return profile.display_name if profile else str(chain_id)


def _number(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def build_web_router() -> APIRouter:
    """Build the web app's JSON routes."""

    router = APIRouter()

    @router.get(CHAINS_PATH, response_model=list[ChainInfo])
    async def chains() -> list[ChainInfo]:
        """Every chain, in display order."""

        return [ChainInfo(slug=p.slug, name=p.display_name) for p in CHAIN_PROFILES]

    @router.get(OVERVIEW_PATH, response_model=Overview)
    async def overview(request: Request) -> Overview:
        """Database size, which chain is cheapest, and when prices were loaded."""

        database = request.app.state.platform.database
        counts = await database.fetch_one(DATABASE_OVERVIEW_SQL, (MANY_CHAINS_THRESHOLD,))
        wins = await database.fetch_all(CHEAPEST_CHAIN_SUMMARY_SQL, (OVERVIEW_MIN_CHAINS,))
        refresh = await database.fetch_one(LAST_REFRESH_SQL)
        products, comparable, many, classified, stores = counts or (0, 0, 0, 0, 0)
        return Overview(
            products=products,
            comparable_products=comparable,
            products_in_many_chains=many,
            many_chains_threshold=MANY_CHAINS_THRESHOLD,
            classified_products=classified,
            stores=stores,
            cheapest_products=wins[0][0] if wins else 0,
            cheapest_tied=wins[0][1] if wins else 0,
            cheapest=[
                ChainWins(
                    slug=_slug(row[2]),
                    name=_name(row[2]),
                    products_priced=row[3],
                    outright=row[4],
                    best_or_tied=row[5],
                )
                for row in wins
            ],
            refreshed_at=refresh[0] if refresh else None,
            latest_extraction_date=refresh[1] if refresh else None,
        )

    @router.get(PRODUCTS_PATH, response_model=list[ProductPrices])
    async def search_products(
        request: Request,
        q: str = Query(min_length=MIN_QUERY_LENGTH, max_length=MAX_QUERY_LENGTH),
        limit: int = Query(DEFAULT_SEARCH_LIMIT, ge=1, le=MAX_SEARCH_LIMIT),
    ) -> list[ProductPrices]:
        """Products whose Hebrew or English name contains `q`, or whose barcode is `q`."""

        term = q.strip()
        pattern = f"%{term}%"
        rows = await request.app.state.platform.database.fetch_all(
            SEARCH_PRODUCTS_WITH_PRICES_SQL, (pattern, pattern, term, limit)
        )
        return [
            ProductPrices(
                item_code=row[0],
                item_name=row[1],
                item_name_en=row[2],
                manufacture_name=row[3],
                best_price=_number(row[4]),
                prices=[
                    ChainPriceOut(chain=_slug(chain_id), price=float(value))
                    for chain_id, value in (row[5] or [])
                    if value is not None
                ],
            )
            for row in rows
        ]

    return router


def mount_web_app(app: FastAPI, directory: Path = WEB_DIRECTORY) -> None:
    """Serve the web app at `/`. Mounted last, so every API route wins over it."""

    if directory.is_dir():
        app.mount("/", StaticFiles(directory=directory, html=True), name="web")
