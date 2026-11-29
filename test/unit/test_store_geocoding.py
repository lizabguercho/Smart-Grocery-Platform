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

BEER_YAAKOV = (31.9420, 34.8340)
BEIT_SHEMESH = (31.7470, 34.9880)
TEL_AVIV = (32.0853, 34.7818)
PETAH_TIKVA = (32.0870, 34.8870)
SHAMIR_17 = (31.9351, 34.8412)
SHAMIR_30 = (31.9370, 34.8430)
ALIYA_1 = (31.7500, 34.9850)
DIZENGOFF_50 = (32.0779, 34.7740)
JABOTINSKY_72 = (32.0900, 34.8700)
# A street with the same name in a town 40 km away: never used for Be'er Ya'akov.
FAR_SHAMIR_17 = (32.3000, 34.8600)
# Jabotinsky 72 in Tel Aviv, with no addr:city: within 10 km of Petah Tikva, but in Tel Aviv.
TA_JABOTINSKY_72 = (32.0883, 34.7806)


@pytest.fixture
def index() -> GeoIndex:
    geo = GeoIndex()
    geo.add_locality(["באר יעקב", "Beer Yaakov"], BEER_YAAKOV)
    geo.add_locality(["בית שמש", "Beit Shemesh"], BEIT_SHEMESH)
    geo.add_locality(["תל אביב–יפו", "Tel Aviv"], TEL_AVIV)  # OSM writes an en dash
    geo.add_locality(["פתח תקווה", "Petah Tikva"], PETAH_TIKVA)
    geo.add_street(["יצחק שמיר", "Yitzhak Shamir"], SHAMIR_30)
    geo.add_address("יצחק שמיר", "17", SHAMIR_17, "באר יעקב")
    geo.add_address("יצחק שמיר", "17", FAR_SHAMIR_17, "נתניה")
    geo.add_address("העלייה", "1", ALIYA_1)
    geo.add_address("דיזנגוף", "50", DIZENGOFF_50, "תל אביב-יפו")
    geo.add_street(["זאב ז'בוטינסקי", "Zeev Jabotinsky"], JABOTINSKY_72)
    geo.add_address("זאב ז'בוטינסקי", "72", TA_JABOTINSKY_72)
    return geo


LOCALITIES = Localities({
    "2530": ("באר יעקב", "BE'ER YA'AQOV"),
    "2610": ("בית שמש", "BET SHEMESH"),
    "5000": ("תל אביב - יפו", "TEL AVIV - YAFO"),
})


@pytest.mark.parametrize("raw, expected", [
    ("שד' יגאל אלון", "שדרות יגאל אלון"),
    ("רח' הרצל", "הרצל"),
    ("Yitzhak  Shamir St.", "yitzhak shamir"),
    ("בֵּית שֶׁמֶשׁ", "בית שמש"),
    ("TEL AVIV - YAFO", "tel aviv yafo"),
    ("תל אביב–יפו", "תל אביב יפו"),
    ("תל אביב - יפו", "תל אביב יפו"),
    ("קריית גת", "קרית גת"),
    ("העלייה", "העליה"),
    (None, ""),
])
def test_normalize(raw, expected) -> None:
    assert normalize(raw) == expected


def test_parse_address_splits_parts_and_finds_the_house_number() -> None:
    parsed = parse_address("שדרות יגאל אלון 12א ,מרכז ביג, בית שמש")

    assert [(p.street, p.house_number) for p in parsed] == [
        ("שדרות יגאל אלון", "12"), ("מרכז ביג", None), ("בית שמש", None)]


def test_cbs_code_and_english_street_reach_the_exact_address(index) -> None:
    result = geocode(StoreAddress(7290027600007, 756, "17 Yitzhak Shamir", "2530"), index, LOCALITIES)

    assert (result.latitude, result.longitude) == SHAMIR_17
    assert (result.precision, result.source) == ("address", "osm")


def test_dashes_do_not_hide_a_city(index) -> None:
    result = geocode(StoreAddress(1, 1, "דיזנגוף 50", "5000"), index, LOCALITIES)

    assert (result.latitude, result.longitude, result.precision) == (*DIZENGOFF_50, "address")


def test_unknown_house_number_falls_back_to_the_street(index) -> None:
    result = geocode(StoreAddress(1, 2, "יצחק שמיר 99", "באר יעקב"), index, LOCALITIES)

    assert result.precision == "street"
    assert SHAMIR_17[0] <= result.latitude <= SHAMIR_30[0]


def test_close_spelling_matches_and_says_so(index) -> None:
    result = geocode(StoreAddress(1, 3, "Yitshak Shamir 17", "Beer Yaakov"), index, LOCALITIES)

    assert (result.precision, result.source) == ("address", "osm-fuzzy")


def test_part_of_a_street_name_matches(index) -> None:
    result = geocode(StoreAddress(1, 4, "Jabotinsky 72", "Petah Tikva"), index, LOCALITIES)

    assert (result.latitude, result.longitude) == JABOTINSKY_72
    assert (result.precision, result.source) == ("street", "osm-partial")


def test_city_written_without_the_part_after_the_dash(index) -> None:
    result = geocode(StoreAddress(1, 9, "דיזנגוף 50", "תל אביב"), index, LOCALITIES)

    assert result.precision == "address"


def test_spelling_variant_of_a_hebrew_street(index) -> None:
    result = geocode(StoreAddress(1, 5, "העליה 1", "2610"), index, LOCALITIES)

    assert (result.latitude, result.longitude, result.precision) == (*ALIYA_1, "address")


def test_unknown_street_falls_back_to_the_locality(index) -> None:
    result = geocode(StoreAddress(1, 6, "מרכז מסחרי נוימן", "בית שמש"), index, LOCALITIES)

    assert (result.latitude, result.longitude, result.precision) == (*BEIT_SHEMESH, "city")


def test_town_spelled_with_fewer_vowel_letters(index) -> None:
    index.add_locality(["קריית גת", "Kiryat Gat"], (31.6100, 34.7642))

    result = geocode(StoreAddress(1, 10, "מלכי ישראל 178", "קרית גת"), index, LOCALITIES)

    assert (result.latitude, result.longitude, result.precision) == (31.6100, 34.7642, "city")


def test_town_close_spelling(index) -> None:
    index.add_locality(["יוקנעם עילית"], (32.6590, 35.1100))

    assert geocode(StoreAddress(1, 11, "x", "יקנעם עילית"), index, LOCALITIES).precision == "city"


def test_town_named_in_the_address_when_the_city_is_missing(index) -> None:
    for city in ("0", "", None):
        result = geocode(StoreAddress(1, 12, "העלייה 1 , בית שמש", city), index, LOCALITIES)
        assert (result.latitude, result.longitude, result.precision) == (*ALIYA_1, "address")


def test_town_named_in_the_store_name(index) -> None:
    result = geocode(StoreAddress(1, 13, "unknown", "0", "דיל בית שמש"), index, LOCALITIES)

    assert (result.latitude, result.longitude, result.precision) == (*BEIT_SHEMESH, "city")


def test_store_name_wins_over_a_place_named_like_a_mall(index) -> None:
    index.add_locality(["שרונה"], (32.7254, 35.4670))  # a kibbutz in the Galilee
    index.add_locality(["כפר סבא"], (32.1782, 34.9076))

    result = geocode(StoreAddress(1, 14, 'מרכז מסחרי "שרונה", דרך השרון 12', "0", "כפר סבא"), index, LOCALITIES)

    assert (result.latitude, result.longitude) == (32.1782, 34.9076)


def test_street_named_after_a_town_is_not_the_town(index) -> None:
    assert geocode(StoreAddress(1, 15, "תל אביב 11", "0", "קרית אליעזר"), index, LOCALITIES) is None


def test_tel_aviv_abbreviation(index) -> None:
    result = geocode(StoreAddress(1, 16, "unknown", "0", 'ת"א סלמה'), index, LOCALITIES)

    assert (result.latitude, result.longitude) == TEL_AVIV


def test_town_name_in_the_street_text_is_ignored(index) -> None:
    index.add_street(["השרון"], (31.7480, 34.9890))  # a street named after the region, in Beit Shemesh

    result = geocode(StoreAddress(1, 17, "העלייה בית שמש 1", "2610"), index, LOCALITIES)

    assert (result.latitude, result.longitude, result.precision) == (*ALIYA_1, "address")


def test_unknown_locality_is_not_placed(index) -> None:
    assert geocode(StoreAddress(1, 7, "הרצל 1", "9999"), index, LOCALITIES) is None
    assert geocode(StoreAddress(1, 8, "הרצל 1", None), index, LOCALITIES) is None
