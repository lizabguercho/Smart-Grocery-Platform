"""Price a basket in every nearby store, and rank the stores.

Pure functions over rows the nearby queries return (no database here), so the
ranking rules are easy to test:

1. Stores that sell every item in the basket come first, cheapest total first.
2. Then stores missing some items: fewest missing first, then cheapest total
   of what they do sell.
3. Ties go to a store whose location is precise (an address or street, not
   just its town's centre, which would always look nearest), then to the
   nearer store, then to the lower (chain_id, store_id), so the order never
   depends on how the database happened to return rows.

`split_total` is the sum of each item's lowest price among the nearby stores:
what the basket would cost if you bought every item where it is cheapest.
It is a reference number for splitting the basket between stores later.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

StoreKey = tuple[int, int]  # (chain_id, store_id)
APPROXIMATE = "city"  # placed at its town's centre (grocery.store_locations.precision)


@dataclass(frozen=True)
class NearbyStore:
    chain_id: int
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

    @property
    def key(self) -> StoreKey:
        return (self.chain_id, self.store_id)

    @classmethod
    def from_row(cls, row: Sequence) -> NearbyStore:
        return cls(
            chain_id=int(row[0]),
            store_id=int(row[1]),
            chain_name=row[2],
            sub_chain_name=row[3],
            store_name=row[4],
            address=row[5],
            city=row[6],
            latitude=float(row[7]),
            longitude=float(row[8]),
            precision=row[9],
            distance_km=float(row[10]),
        )


@dataclass(frozen=True)
class ItemPrice:
    chain_id: int
    store_id: int
    item_code: int
    price: Decimal

    @property
    def store_key(self) -> StoreKey:
        return (self.chain_id, self.store_id)

    @classmethod
    def from_row(cls, row: Sequence) -> ItemPrice:
        return cls(chain_id=int(row[0]), store_id=int(row[1]), item_code=int(row[2]), price=Decimal(row[3]))


@dataclass(frozen=True)
class StoreBasket:
    store: NearbyStore
    prices: dict[int, Decimal]  # item_code -> price, only the items this store sells
    missing: tuple[int, ...]  # item codes in basket order

    @property
    def total(self) -> Decimal:
        return sum(self.prices.values(), Decimal(0))

    @property
    def complete(self) -> bool:
        return not self.missing


@dataclass(frozen=True)
class BasketResult:
    stores: list[StoreBasket]
    split_total: Decimal | None  # None when some item is sold nowhere nearby
    unavailable: tuple[int, ...] = field(default=())  # sold by no nearby store


def unique_in_order(item_codes: Iterable[int]) -> list[int]:
    """Drop repeated item codes, keeping the first occurrence's position."""

    return list(dict.fromkeys(item_codes))


def price_basket(
    item_codes: Sequence[int],
    stores: Iterable[NearbyStore],
    prices: Iterable[ItemPrice],
) -> BasketResult:
    """Total the basket in every store and rank the stores (see module docstring)."""

    wanted = unique_in_order(item_codes)
    by_store: dict[StoreKey, dict[int, Decimal]] = {}
    for item in prices:
        by_store.setdefault(item.store_key, {})[item.item_code] = item.price

    baskets: list[StoreBasket] = []
    for store in stores:
        store_prices = {code: price for code, price in by_store.get(store.key, {}).items() if code in wanted}
        missing = tuple(code for code in wanted if code not in store_prices)
        baskets.append(StoreBasket(store=store, prices=store_prices, missing=missing))

    baskets.sort(key=lambda b: (
        len(b.missing), b.total, b.store.precision == APPROXIMATE, b.store.distance_km, b.store.key,
    ))

    cheapest: dict[int, Decimal] = {}
    for basket in baskets:
        for code, price in basket.prices.items():
            if code not in cheapest or price < cheapest[code]:
                cheapest[code] = price
    unavailable = tuple(code for code in wanted if code not in cheapest)
    split_total = None if unavailable or not wanted else sum(cheapest.values(), Decimal(0))
    return BasketResult(stores=baskets, split_total=split_total, unavailable=unavailable)
