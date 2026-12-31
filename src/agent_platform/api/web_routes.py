"""Read-only JSON routes for the web app, and the web app's static files.

The web app (`web/`, in Ezri's style) is served at `/`; the original analyst
chat UI stays at `/ui`. The routes below reuse the chat service's read-only
database pool, so the web app can never write either.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

import pydantic
from fastapi import APIRouter, FastAPI, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.staticfiles import StaticFiles

from src.agent_platform.errors import ProductNotFoundError
from src.agent_platform.grocery.chains import CHAIN_PROFILES, profile_for_chain_id
from src.agent_platform.grocery.fresh_produce import (
    FRESH_PRICE_DAYS,
    fresh_produce_search,
)
from src.agent_platform.grocery.nearby import (
    APPROXIMATE,
    ItemPrice,
    NearbyStore,
    StoreBasket,
    price_basket,
    unique_in_order,
)
from src.agent_platform.grocery.pictures import PictureStore
from src.agent_platform.grocery.product_options import product_options
from src.agent_platform.grocery.product_search import (
    product_by_code,
    search_products_with_prices,
)
from src.agent_platform.grocery.queries import (
    ALL_STORES_SQL,
    CHEAPEST_CHAIN_SUMMARY_SQL,
    DATABASE_OVERVIEW_SQL,
    LAST_REFRESH_SQL,
    NEARBY_ITEM_PRICES_SQL,
    NEARBY_STORES_SQL,
    PRODUCT_DETAILS_SQL,
    PRODUCT_NAMES_SQL,
)
from src.agent_platform.grocery.records import MANY_CHAINS_THRESHOLD
from src.agent_platform.grocery.same_product import (
    is_priced_per_kilogram,
    same_product_key,
)

WEB_DIRECTORY = Path(__file__).resolve().parents[3] / "web"
OVERVIEW_PATH = "/api/overview"
# Longer numbers are not barcodes and would not fit the database column.
MAX_BARCODE_DIGITS = 14
PRODUCTS_PATH = "/api/products"
CHAINS_PATH = "/api/chains"
STORES_PATH = "/api/stores"
NEARBY_STORES_PATH = "/api/stores/nearby"
PRODUCT_STORES_PATH = "/api/products/{item_code}/stores"
PRODUCT_PICTURE_PATH = "/api/products/{item_code}/picture"
PRODUCT_BY_BARCODE_PATH = "/api/products/barcode/{code}"
# EAN-8 up to GTIN-14; UPC-E (6 digits) too. item_code is a bigint, so leading zeros are dropped.
BARCODE_PATTERN = r"^\d{6,14}$"
NOT_FOUND_MESSAGE = "Barcode {code} is not in the chains' price files."
BASKET_NEARBY_PATH = "/api/basket/nearby"

# A browser keeps a picture for a month; a missing one is asked for again.
PICTURE_CACHE = "private, max-age=2592000"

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


# Nearby search: the radius is a filter, chosen from these (km). The short ones are walking range.
ALLOWED_RADII_KM = (0.2, 0.5, 1.0, 5.0, 10.0, 15.0, 30.0)
DEFAULT_RADIUS_KM = 1.0
# Below this radius, stores placed only at their town's centre are left out: at walking
# range, "0.0 km from you" would be a guess, not a distance.
APPROXIMATE_MIN_RADIUS_KM = 5.0


def _allowed_radius(value: float) -> float:
    if value not in ALLOWED_RADII_KM:
        allowed = ", ".join(f"{r:g}" for r in ALLOWED_RADII_KM)
        raise ValueError(f"radius_km must be one of {allowed}")
    return value


RadiusKm = Annotated[float, pydantic.AfterValidator(_allowed_radius)]
MAX_BASKET_ITEMS = 100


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

    `prices` is empty when only one chain sells the product (not comparable), except for
    fresh produce, which is compared by name.
    `only_in_chains`: fresh produce whose barcode other chains may use for something else;
    only these chains' prices for it count (see grocery/fresh_produce.py). None: every chain.
    `same_product` is set for loose produce priced per kilogram: results with the same
    value are one product from different growers (see grocery/same_product.py).
    `size`, `fat_percent` and `kinds` tell versions apart (see grocery/product_options.py).
    """

    item_code: int
    item_name: str | None
    item_name_en: str | None
    manufacture_name: str | None
    prices: list[ChainPriceOut]
    best_price: float | None
    per_kilogram: bool = False
    same_product: str | None = None
    only_in_chains: list[str] | None = None
    size: str | None = None
    size_order: float = 0
    fat_percent: float | None = None
    kinds: list[str] = pydantic.Field(default_factory=list)
    image_url: str | None = None


def _slug(chain_id: int) -> str:
    profile = profile_for_chain_id(chain_id)
    return profile.slug if profile else str(chain_id)


def _name(chain_id: int) -> str:
    profile = profile_for_chain_id(chain_id)
    return profile.display_name if profile else str(chain_id)


class StoreInfo(pydantic.BaseModel):
    """A store as the chain's Stores file describes it, and its location if geocoded."""

    chain_id: int
    store_id: int
    chain_name: str | None
    sub_chain_name: str | None
    store_name: str | None
    address: str | None
    city: str | None
    zip_code: str | None
    latitude: float | None
    longitude: float | None
    precision: str | None


class NearbyStoreOut(pydantic.BaseModel):
    """A store within the radius. precision: how exact the location is (address/street/city).

    `chain` is the chain's slug (it keys colours in the web app), `chain_label` its display name.
    """

    chain_id: int
    chain: str
    chain_label: str
    store_id: int
    chain_name: str | None
    sub_chain_name: str | None
    store_name: str | None
    address: str | None
    city: str | None
    latitude: float
    longitude: float
    precision: str
    distance_km: float


class StorePrice(pydantic.BaseModel):
    """One product's current price in one nearby store."""

    store: NearbyStoreOut
    price: float


class ProductNearby(pydantic.BaseModel):
    """One product's price in every nearby store that sells it, cheapest first."""

    item_code: int
    item_name: str | None
    item_name_en: str | None
    stores: list[StorePrice]


class BasketRequest(pydantic.BaseModel):
    item_codes: list[int] = pydantic.Field(min_length=1, max_length=MAX_BASKET_ITEMS)
    latitude: float = pydantic.Field(ge=-90, le=90)
    longitude: float = pydantic.Field(ge=-180, le=180)
    radius_km: RadiusKm = DEFAULT_RADIUS_KM


class BasketItemPrice(pydantic.BaseModel):
    item_code: int
    price: float


class StoreBasketOut(pydantic.BaseModel):
    """The basket in one store: total of what it sells, and what it lacks."""

    store: NearbyStoreOut
    total: float
    items_found: int
    complete: bool
    missing: list[int]
    prices: list[BasketItemPrice]


class BasketItem(pydantic.BaseModel):
    item_code: int
    item_name: str | None
    item_name_en: str | None
    manufacture_name: str | None


class BasketNearby(pydantic.BaseModel):
    """Stores in range ranked by basket price (complete baskets first)."""

    radius_km: float
    items: list[BasketItem]
    stores: list[StoreBasketOut]
    split_total: float | None
    unavailable: list[int]


def _product_prices(row) -> ProductPrices:
    """A row of SEARCH_PRODUCTS_WITH_PRICES_SQL or PRODUCT_BY_CODE_SQL as the web app's product."""

    return ProductPrices(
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


async def _with_details(database: Any, products: list[ProductPrices]) -> list[ProductPrices]:
    """Add each product's picture, size and kind, and mark loose produce that is one product."""

    if not products:
        return products
    rows = await database.fetch_all(PRODUCT_DETAILS_SQL, ([product.item_code for product in products],))
    details = {row[0]: row[1:] for row in rows}
    for product in products:
        if product.item_code not in details:
            continue
        unit_qty, unit_of_measure, is_weighted, quantity, image_url = details[product.item_code]
        product.image_url = PRODUCT_PICTURE_PATH.format(item_code=product.item_code) if image_url else None
        product.per_kilogram = is_priced_per_kilogram(unit_qty, unit_of_measure, is_weighted)
        if product.per_kilogram:
            product.same_product = same_product_key(product.item_name)
        if product.prices and fresh_produce_search([product.item_name or ""]):
            product.only_in_chains = [price.chain for price in product.prices]
        options = product_options(product.item_name, None if product.per_kilogram else unit_qty, quantity)
        product.size, product.size_order = options.size, options.size_order
        product.fat_percent, product.kinds = options.fat_percent, list(options.kinds)
    return products


def _number(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _store_out(store: NearbyStore) -> NearbyStoreOut:
    return NearbyStoreOut(**store.__dict__, chain=_slug(store.chain_id), chain_label=_name(store.chain_id))


def _basket_out(basket: StoreBasket) -> StoreBasketOut:
    return StoreBasketOut(
        store=_store_out(basket.store),
        total=float(basket.total),
        items_found=len(basket.prices),
        complete=basket.complete,
        missing=list(basket.missing),
        prices=[BasketItemPrice(item_code=code, price=float(price)) for code, price in basket.prices.items()],
    )


def build_web_router() -> APIRouter:
    """Build the web app's JSON routes."""

    router = APIRouter()
    pictures = PictureStore()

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
        """Products by Hebrew or English name, best match first, or the one whose barcode is `q`."""

        term = q.strip()
        database = request.app.state.platform.database
        if term.isdecimal() and len(term) <= MAX_BARCODE_DIGITS:
            row = await product_by_code(database, int(term))
            if row is not None:
                return await _with_details(database, [_product_prices(row)])
        rows = await search_products_with_prices(database, term, limit)
        return await _with_details(database, [_product_prices(row) for row in rows])

    @router.get(PRODUCT_BY_BARCODE_PATH, response_model=ProductPrices)
    async def product_by_barcode(
        request: Request, code: str = PathParam(pattern=BARCODE_PATTERN)
    ) -> ProductPrices:
        """The product with this barcode (as scanned: leading zeros allowed), or 404."""

        database = request.app.state.platform.database
        row = await product_by_code(database, int(code))
        if row is None:
            raise ProductNotFoundError(NOT_FOUND_MESSAGE.format(code=code))
        [product] = await _with_details(database, [_product_prices(row)])
        return product

    @router.get(PRODUCT_PICTURE_PATH, response_class=Response)
    async def product_picture(request: Request, item_code: int = PathParam(ge=1, lt=10**MAX_BARCODE_DIGITS)) -> Response:
        """The product's front picture (JPEG, from Open Food Facts), or 404."""

        rows = await request.app.state.platform.database.fetch_all(PRODUCT_DETAILS_SQL, ([item_code],))
        url = rows[0][5] if rows else None
        picture = await pictures.get(url) if url else None
        if picture is None:
            return Response(status_code=404, headers={"Cache-Control": "no-store"})
        return Response(picture, media_type="image/jpeg", headers={"Cache-Control": PICTURE_CACHE, "X-Content-Type-Options": "nosniff"})

    async def nearby_stores_and_prices(
        request: Request, item_codes: list[int], latitude: float, longitude: float, radius_km: float
    ) -> tuple[list[NearbyStore], list[ItemPrice]]:
        database = request.app.state.platform.database
        here = (latitude, longitude, radius_km)
        stores = await stores_in_range(request, *here)
        if not stores:
            return [], []
        price_rows = await database.fetch_all(NEARBY_ITEM_PRICES_SQL, (*here, item_codes, FRESH_PRICE_DAYS))
        return stores, [ItemPrice.from_row(row) for row in price_rows]

    async def stores_in_range(request: Request, latitude: float, longitude: float, radius_km: float) -> list[NearbyStore]:
        rows = await request.app.state.platform.database.fetch_all(NEARBY_STORES_SQL, (latitude, longitude, radius_km))
        stores = [NearbyStore.from_row(row) for row in rows]
        if radius_km < APPROXIMATE_MIN_RADIUS_KM:
            stores = [store for store in stores if store.precision != APPROXIMATE]
        return stores

    @router.get(STORES_PATH, response_model=list[StoreInfo])
    async def all_stores(request: Request) -> list[StoreInfo]:
        """Every store, with its location when it has been geocoded."""

        rows = await request.app.state.platform.database.fetch_all(ALL_STORES_SQL)
        return [
            StoreInfo(
                chain_id=row[0], store_id=row[1], chain_name=row[2], sub_chain_name=row[3],
                store_name=row[4], address=row[5], city=row[6], zip_code=row[7],
                latitude=row[8], longitude=row[9], precision=row[10],
            )
            for row in rows
        ]

    @router.get(NEARBY_STORES_PATH, response_model=list[NearbyStoreOut])
    async def nearby_stores(
        request: Request,
        lat: float = Query(ge=-90, le=90),
        lon: float = Query(ge=-180, le=180),
        radius_km: RadiusKm = DEFAULT_RADIUS_KM,
    ) -> list[NearbyStoreOut]:
        """Stores within `radius_km` of (lat, lon), nearest first.

        Below 5 km, stores located only at their town's centre are left out.
        """

        return [_store_out(store) for store in await stores_in_range(request, lat, lon, radius_km)]

    @router.get(PRODUCT_STORES_PATH, response_model=ProductNearby)
    async def product_nearby(
        request: Request,
        item_code: int = PathParam(ge=1),
        lat: float = Query(ge=-90, le=90),
        lon: float = Query(ge=-180, le=180),
        radius_km: RadiusKm = DEFAULT_RADIUS_KM,
    ) -> ProductNearby:
        """One product's current price in each nearby store, cheapest first, then nearest."""

        stores, prices = await nearby_stores_and_prices(request, [item_code], lat, lon, radius_km)
        by_key = {store.key: store for store in stores}
        found = sorted(
            (p for p in prices if p.item_code == item_code and p.store_key in by_key),
            key=lambda p: (p.price, by_key[p.store_key].distance_km, p.store_key),
        )
        name = await request.app.state.platform.database.fetch_one(PRODUCT_NAMES_SQL, ([item_code],))
        return ProductNearby(
            item_code=item_code,
            item_name=name[1] if name else None,
            item_name_en=name[2] if name else None,
            stores=[StorePrice(store=_store_out(by_key[p.store_key]), price=float(p.price)) for p in found],
        )

    @router.post(BASKET_NEARBY_PATH, response_model=BasketNearby)
    async def basket_nearby(request: Request, basket: BasketRequest) -> BasketNearby:
        """Every store in range with the basket's total there, best first (see grocery/nearby.py)."""

        item_codes = unique_in_order(basket.item_codes)
        stores, prices = await nearby_stores_and_prices(
            request, item_codes, basket.latitude, basket.longitude, basket.radius_km
        )
        result = price_basket(item_codes, stores, prices)
        name_rows = await request.app.state.platform.database.fetch_all(PRODUCT_NAMES_SQL, (item_codes,))
        names = {row[0]: row for row in name_rows}
        return BasketNearby(
            radius_km=basket.radius_km,
            items=[
                BasketItem(
                    item_code=code,
                    item_name=names[code][1] if code in names else None,
                    item_name_en=names[code][2] if code in names else None,
                    manufacture_name=names[code][3] if code in names else None,
                )
                for code in item_codes
            ],
            stores=[_basket_out(b) for b in result.stores],
            split_total=_number(result.split_total),
            unavailable=list(result.unavailable),
        )

    return router


class FreshStaticFiles(StaticFiles):
    """Static files the browser must check with the server before reusing.

    Without this header browsers guess how long a file stays fresh, so the
    installed app kept showing the old version for hours after an update. An
    unchanged file still costs only a short 304 answer.
    """

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def mount_web_app(app: FastAPI, directory: Path = WEB_DIRECTORY) -> None:
    """Serve the web app at `/`. Mounted last, so every API route wins over it."""

    if directory.is_dir():
        app.mount("/", FreshStaticFiles(directory=directory, html=True), name="web")
