"""What a shopper picks between when a search finds many versions of a product.

"Milk" finds 30 cartons that differ by size, fat and kind (lactose-free, goat…).
These are read from the product's name first, because the name is what is printed
on the pack, and from the chains' unit columns when the name states no size.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from src.measurement_extraction.rules import NUMBER, extract
from src.measurement_extraction.schema import Role
from src.measurement_extraction.units import GRAM, canonicalize, lookup_unit

# Smaller amounts in the unit columns are placeholders, such as "1 millilitre" for a litre of milk.
_MIN_LISTED_AMOUNT = Decimal(5)
_THOUSAND = Decimal(1000)
_PROTEIN = re.compile(rf"{NUMBER}\s*(?:גרם|גר|ג)['׳]?\s*חלבון")
_MULTIPACK = re.compile(rf"(?<![\d.,])(\d{{1,2}})\s*[*xX×]\s*({NUMBER})\s*([א-תa-zA-Z\"'׳״]+)")
_PIECES = re.compile(r"[*xX×]\s*(\d+)|(\d+)\s*[*xX×]")
_PIECES_UNIT = "יחיד"
_PERCENT = re.compile(rf"({NUMBER})\s*%")
_DAIRY = ("חלב", "יוגורט", "קוטג", "גבינ", "שמנת", "לבן", "שומן", "מעדן", "אשל")
_MAX_FAT_PERCENT = 60
_KINDS = (
    ("Lactose-free", ("נטול לקטוז", "ללא לקטוז", "דל לקטוז")),
    ("Goat", ("עיזים", "עזים")),
    ("Sheep", ("כבשים",)),
    ("Organic", ("אורגנ",)),
    ("Free-range", ("חופש",)),
    ("Omega 3", ("אומגה",)),
    ("Gluten-free", ("ללא גלוטן",)),
    ("Sugar-free", ("ללא סוכר",)),
)


@dataclass(frozen=True)
class ProductOptions:
    size: str | None = None  # "1.5 L", "3 × 400 g", "12 pieces"
    size_order: float = 0  # total grams, millilitres or pieces, to sort sizes
    fat_percent: float | None = None
    kinds: tuple[str, ...] = ()


def product_options(name: str | None, unit_qty: str | None, quantity: Decimal | None) -> ProductOptions:
    title = name or ""
    size, order = _size(title, unit_qty, quantity)
    return ProductOptions(
        size=size,
        size_order=float(order),
        fat_percent=_fat_percent(title),
        kinds=tuple(kind for kind, words in _KINDS if any(word in title for word in words)),
    )


def _size(title: str, unit_qty: str | None, quantity: Decimal | None) -> tuple[str | None, Decimal]:
    title = _PROTEIN.sub(" ", title)  # "20 grams of protein" is not the pack's size
    multipack = _MULTIPACK.search(title)
    if multipack and lookup_unit(multipack[3]):
        amount, unit, _ = canonicalize(Decimal(multipack[2].replace(",", ".")), multipack[3])
        return f"{int(multipack[1])} × {_amount_label(amount, unit)}", amount * int(multipack[1])

    found = extract(title).annotation.measurements
    entry = found[0] if found else None
    if entry and entry.amount and entry.unit and entry.measurement_role is Role.CONTENTS:
        return _amount_label(entry.amount, entry.unit), entry.amount
    pieces = entry.package_count if entry and not entry.amount else None
    if pieces is None and _PIECES_UNIT in (unit_qty or ""):
        match = _PIECES.search(title)
        pieces = int(match[1] or match[2]) if match else int(quantity or 0)
    if pieces is not None:
        return (f"{pieces} pieces", Decimal(pieces)) if pieces > 1 else (None, Decimal(0))
    amount, unit, _ = canonicalize(quantity, (unit_qty or "").replace("גרמים", "גרם"))
    if amount and unit and amount >= _MIN_LISTED_AMOUNT:
        return _amount_label(amount, unit), amount
    return None, Decimal(0)


def _amount_label(amount: Decimal, unit: str) -> str:
    small, large = ("g", "kg") if unit == GRAM else ("ml", "L")
    if amount >= _THOUSAND:
        return f"{_plain(amount / _THOUSAND)} {large}"
    return f"{_plain(amount)} {small}"


def _plain(number: Decimal) -> str:
    return f"{number.normalize():f}"


def _fat_percent(title: str) -> float | None:
    match = _PERCENT.search(title)
    if not match or not any(word in title for word in _DAIRY):
        return None
    percent = float(match[1].replace(",", "."))
    return percent if percent <= _MAX_FAT_PERCENT else None
