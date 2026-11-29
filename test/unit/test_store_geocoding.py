"""Tests for offline store geocoding (an in-memory index; no OSM file, no pyosmium)."""

from __future__ import annotations

import pytest

from src.store_geocoding.geocoder import (
    GeoIndex,
    Localities,
    StoreAddress,
    geocode,
    normalize,
    parse_address,
)
from src.store_geocoding.osm_index import NearestLocality

BEER_YAAKOV = (31.9420, 34.8340)
BEIT_SHEMESH = (31.7470, 34.9880)
SHAMIR_17 = (31.9351, 34.8412)
SHAMIR_30 = (31.9370, 34.8430)
ALIYA_1 = (31.7500, 34.9850)


@pytest.fixture
def index() -> GeoIndex:
    geo = GeoIndex()
    geo.add_locality(["באר יעקב", "Be'er Ya'akov"], BEER_YAAKOV)
    geo.add_locality(["בית שמש", "Beit Shemesh"], BEIT_SHEMESH)
    by = geo.locality("באר יעקב")
    bs = geo.locality("בית שמש")
    geo.add_street(by, ["יצחק שמיר", "Yitzhak Shamir"], SHAMIR_30)
    geo.add_address(by, "יצחק שמיר", "17", SHAMIR_17)
    geo.add_address(bs, "העלייה", "1", ALIYA_1)
    return geo


LOCALITIES = Localities({"2530": ("באר יעקב", "BE'ER YA'AQOV"), "2610": ("בית שמש", "BET SHEMESH")})


@pytest.mark.parametrize("raw, expected", [
    ("שד' יגאל אלון", "שדרות יגאל אלון"),
    ("רח' הרצל", "הרצל"),
    ("Yitzhak  Shamir St.", "yitzhak shamir"),
    ("בֵּית שֶׁמֶשׁ", "בית שמש"),
    ("TEL AVIV - YAFO", "tel aviv yafo"),
    (None, ""),
])
def test_normalize(raw, expected) -> None:
    assert normalize(raw) == expected


def test_parse_address_splits_parts_and_finds_the_house_number() -> None:
    parsed = parse_address("שדרות יגאל אלון 12א ,מרכז ביג, בית שמש")

    assert [(p.street, p.house_number) for p in parsed] == [
        ("שדרות יגאל אלון", "12"), ("מרכז ביג", None), ("בית שמש", None)]


def test_cbs_code_and_english_street_reach_the_exact_address(index) -> None:
    store = StoreAddress(7290027600007, 756, "17 Yitzhak Shamir", "2530")

    result = geocode(store, index, LOCALITIES)

    assert (result.latitude, result.longitude) == SHAMIR_17
    assert (result.precision, result.source) == ("address", "osm")


def test_unknown_house_number_falls_back_to_the_street(index) -> None:
    result = geocode(StoreAddress(1, 1, "יצחק שמיר 99", "באר יעקב"), index, LOCALITIES)

    assert result.precision == "street"
    assert SHAMIR_17[0] <= result.latitude <= SHAMIR_30[0]


def test_close_spelling_matches_and_says_so(index) -> None:
    result = geocode(StoreAddress(1, 2, "Yitshak Shamir 17", "Be'er Ya'akov"), index, LOCALITIES)

    assert (result.precision, result.source) == ("address", "osm-fuzzy")


def test_unknown_street_falls_back_to_the_locality(index) -> None:
    result = geocode(StoreAddress(1, 3, "מרכז מסחרי נוימן", "בית שמש"), index, LOCALITIES)

    assert (result.latitude, result.longitude, result.precision) == (*BEIT_SHEMESH, "city")


def test_unknown_locality_is_not_placed(index) -> None:
    assert geocode(StoreAddress(1, 4, "הרצל 1", "9999"), index, LOCALITIES) is None
    assert geocode(StoreAddress(1, 5, "הרצל 1", None), index, LOCALITIES) is None


def test_nearest_locality_within_range_only() -> None:
    nearest = NearestLocality({"באר יעקב": BEER_YAAKOV, "בית שמש": BEIT_SHEMESH})

    assert nearest((31.94, 34.84)) == "באר יעקב"
    assert nearest((29.55, 34.95)) is None  # Eilat: nothing within range
