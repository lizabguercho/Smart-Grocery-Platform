"""Tests for recognising loose produce sold under several barcodes."""

from __future__ import annotations

import pytest

from src.agent_platform.grocery.same_product import (
    is_priced_per_kilogram,
    same_product_key,
)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("עגבניה מגי", "עגבניות מגי"),
        ("עגבניה מגי ארוזה (ק)", "עגבניה מגי טעם ישראלי"),
        ("עגבניה  טום(מגי)", "עגבניה מגי טום"),
        ("מלפפון", "מלפפונים"),
        ("בצל יבש", "בצל יבש ארוז"),
        ("תפוח אדמה לבן", "תפוחי אדמה לבנים"),
    ],
)
def test_the_same_loose_product_has_one_key(one: str, other: str) -> None:
    assert same_product_key(one) == same_product_key(other) is not None


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("עגבניה מגי", "עגבניה מגי אורגנית"),
        ("עגבניה מגי", "עגבניה מגי פרימיום"),
        ("עגבניה מגי", "עגבניה שרי"),
        ("בצל יבש", "בצל סגול"),
        ("תפוח אדמה", "תפוח אדמה אדום"),
        ("תפוח עץ", "תפוח אדמה"),
        ("חזה עוף", "כנפי עוף"),
    ],
)
def test_different_products_have_different_keys(one: str, other: str) -> None:
    assert same_product_key(one) != same_product_key(other)


@pytest.mark.parametrize("name", [None, "", " (ק) ", "טעם ישראלי"])
def test_a_name_without_product_words_has_no_key(name: str | None) -> None:
    assert same_product_key(name) is None


@pytest.mark.parametrize(
    ("unit_qty", "unit_of_measure", "is_weighted", "expected"),
    [
        ("קילוגרם", "1 קילוגרם", True, True),
        ("לא ידוע", "קילוגרם", True, True),
        ("גרם", "100 גרם", False, False),
        ("קילוגרם", "1 קילוגרם", False, False),
        ("קילוגרם", "1 קילוגרם", None, False),
        ("יחידה", None, True, False),
    ],
)
def test_priced_per_kilogram_needs_weighing_and_a_kilogram_unit(
    unit_qty: str | None, unit_of_measure: str | None, is_weighted: bool | None, expected: bool
) -> None:
    assert is_priced_per_kilogram(unit_qty, unit_of_measure, is_weighted) is expected
