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

from src.agent_platform.grocery.queries import (
    CHEAPEST_CHAIN_SUMMARY_SQL,
    DATABASE_OVERVIEW_SQL,
    LAST_REFRESH_SQL,
    SEARCH_PRODUCTS_WITH_PRICES_SQL,
)

WEB_DIRECTORY = Path(__file__).resolve().parents[3] / "web"
OVERVIEW_PATH = "/api/overview"
PRODUCTS_PATH = "/api/products"

MIN_QUERY_LENGTH = 2
MAX_QUERY_LENGTH = 80
DEFAULT_SEARCH_LIMIT = 30
MAX_SEARCH_LIMIT = 100
# The overview counts a chain as cheapest only among products all three sell.
OVERVIEW_MIN_CHAINS = 3


class ChainWins(pydantic.BaseModel):
    """How often each chain is the cheapest, among products all three sell."""

    products: int
    shufersal: int
    rami_levy: int
    victory: int
    tied: int


class Overview(pydantic.BaseModel):
    """Headline numbers for the web app's home page."""

    products: int
    comparable_products: int
    products_in_all_three_chains: int
    classified_products: int
    stores: int
    cheapest: ChainWins | None
    refreshed_at: datetime | None
    latest_extraction_date: date | None


class ProductPrices(pydantic.BaseModel):
    """One product and its representative price in each chain (None: not sold)."""

    item_code: int
    item_name: str | None
    item_name_en: str | None
    manufacture_name: str | None
    shufersal_price: float | None
    rami_levy_price: float | None
    victory_price: float | None
    best_price: float | None


def _number(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def build_web_router() -> APIRouter:
    """Build the web app's JSON routes."""

    router = APIRouter()

    @router.get(OVERVIEW_PATH, response_model=Overview)
    async def overview(request: Request) -> Overview:
        """Database size, which chain is cheapest, and when prices were loaded."""

        database = request.app.state.platform.database
        counts = await database.fetch_one(DATABASE_OVERVIEW_SQL)
        summary = await database.fetch_one(
            CHEAPEST_CHAIN_SUMMARY_SQL, (OVERVIEW_MIN_CHAINS,)
        )
        refresh = await database.fetch_one(LAST_REFRESH_SQL)
        cheapest = None
        if summary and summary[0]:
            cheapest = ChainWins(
                products=summary[0],
                shufersal=summary[1],
                rami_levy=summary[2],
                victory=summary[3],
                tied=summary[7],
            )
        products, comparable, all_three, classified, stores = counts or (0, 0, 0, 0, 0)
        return Overview(
            products=products,
            comparable_products=comparable,
            products_in_all_three_chains=all_three,
            classified_products=classified,
            stores=stores,
            cheapest=cheapest,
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
                shufersal_price=_number(row[4]),
                rami_levy_price=_number(row[5]),
                victory_price=_number(row[6]),
                best_price=_number(row[7]),
            )
            for row in rows
        ]

    return router


def mount_web_app(app: FastAPI, directory: Path = WEB_DIRECTORY) -> None:
    """Serve the web app at `/`. Mounted last, so every API route wins over it."""

    if directory.is_dir():
        app.mount("/", StaticFiles(directory=directory, html=True), name="web")
