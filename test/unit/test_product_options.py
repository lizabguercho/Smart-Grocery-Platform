"""Tests for telling versions of a product apart (names are real ones from the chains' files)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.agent_platform.grocery.product_options import product_options


@pytest.mark.parametrize(
    ("name", "unit_qty", "quantity", "size"),
    [
        ("חלב תנובה 3% שומן 2 ליטר בקרטון", "ליטר", 2, "2 L"),
        ("חלב בבקבוק 3% מהדרין 1 ליטר", "מיליליטר", 1, "1 L"),  # the column says 1 ml
        ("חלב יטבתה 3% שומן מועשר בסידן", "ליטר", 1, "1 L"),  # only the column knows
        ("חלב הארץ יוגורט עיזים לשתיה", "מיליליטר", 500, "500 ml"),
        ("יוגורט PRO לבן 0% 21 גרם חלבון בגביע", "גרם", 200, "200 g"),  # protein is not the size
        ("עגבניות חתוכות דק פולפה 3*400 גרם", "גרם", 1200, "3 × 400 g"),
        ("ביצים 18 יח M פיקוח", "יחידות", 1, "18 pieces"),
        ("ביצים חופש *12 גודל L", "יחידות", 1, "12 pieces"),
        ("ביצים אורגני L 12 יח מ.לסר", "קילוגרם", 1, "12 pieces"),
        ("אורז יסמין מדליה 5 ק\"ג", "קילוגרם", 5, "5 kg"),
        ("מטאטא", "יחידות", 1, None),
        ("מוצר", None, None, None),
        (None, None, None, None),
    ],
)
def test_size(name: str | None, unit_qty: str | None, quantity: int | None, size: str | None) -> None:
    amount = None if quantity is None else Decimal(quantity)
    assert product_options(name, unit_qty, amount).size == size


def test_sizes_sort_by_the_real_amount() -> None:
    names = ["חלב 2 ליטר", "חלב 500 מל", "חלב 1.5 ליטר", "חלב 1 ליטר"]
    options = sorted((product_options(name, None, None) for name in names), key=lambda o: o.size_order)
    assert [o.size for o in options] == ["500 ml", "1 L", "1.5 L", "2 L"]


@pytest.mark.parametrize(
    ("name", "fat"),
    [("חלב 1 ליטר 1%", 1.0), ("יוגורט ביו 1.7%", 1.7), ("יוגורט 0%", 0.0), ("לחם שיפון 100%", None), ("קפה נמס +15%", None)],
)
def test_fat_is_read_from_dairy_only(name: str, fat: float | None) -> None:
    assert product_options(name, None, None).fat_percent == fat


def test_kinds() -> None:
    assert product_options("חלב נטול לקטוז 2%", None, None).kinds == ("Lactose-free",)
    assert product_options("חלב עיזים אורגני", None, None).kinds == ("Goat", "Organic")
    assert product_options("חלב 3%", None, None).kinds == ()
