"""Tests for the Open Food Facts loader (no network, no database)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from src.database_loader import open_food_facts as off

EXPORT_DAY = date(2026, 11, 28)
HEADER = "code\tlast_modified_t\tproduct_name\tgeneric_name\tquantity\tbrands\tproduct_quantity"


def export(*rows: str) -> list[str]:
    return [HEADER + "\n", *(row + "\n" for row in rows)]


def test_normalize_code_drops_leading_zeros_and_rejects_non_digits() -> None:
    assert off.normalize_code("0059096917") == "59096917"
    assert off.normalize_code(" 7290000066318 ") == "7290000066318"
    assert off.normalize_code("abc") is None
    assert off.normalize_code("000") is None
    assert off.normalize_code(None) is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("במבה", ("במבה", None)),
        ("Bamba peanut snack", (None, "Bamba peanut snack")),
        ("פסטה Barilla", ("פסטה Barilla", None)),  # any Hebrew makes it the Hebrew name
        ("123", (None, None)),
        ("", (None, None)),
        (None, (None, None)),
    ],
)
def test_split_name_by_script(name, expected) -> None:
    assert off.split_name(name) == expected


def test_parse_export_keeps_only_wanted_codes_with_some_data() -> None:
    lines = export(
        "7290000066318\t1700000000\tבמבה\tחטיף בוטנים\t80 ג\tאסם\t80",
        "0080052760\t1700000000\tKinder bueno\t\t43 g\tKinder\t43",
        "1111111111111\t1700000000\tNot ours\t\t1 kg\t\t1000",
        "7290000209012\t1700000000\t\t\t\t\t",  # ours, but nothing usable
        "7290000066318\t1600000000\tDuplicate\t\t\t\t",  # later duplicate ignored
    )
    wanted = {"7290000066318", "80052760", "7290000209012"}

    products = list(off.parse_export(lines, "openfoodfacts", wanted, EXPORT_DAY))

    assert [p.item_code for p in products] == [7290000066318, 80052760]
    bamba, kinder = products
    assert (bamba.name_he, bamba.name_latin, bamba.brands, bamba.quantity) == ("במבה", None, "אסם", "80 ג")
    assert bamba.product_quantity == 80.0
    assert bamba.source_last_modified == datetime.fromtimestamp(1700000000, tz=UTC)
    assert (kinder.name_he, kinder.name_latin) == (None, "Kinder bueno")
    assert kinder.export_date == EXPORT_DAY
    assert kinder.generic_name is None


def test_parse_export_keeps_pictures_from_the_sources_own_servers_only() -> None:
    picture = "https://images.openfoodfacts.org/images/products/729/000/413/1074/front_en.84.200.jpg"
    lines = [
        "code\tproduct_name\timage_small_url\n",
        f"1\t\t{picture}\n",  # a picture alone is worth keeping
        "2\tMilk\thttps://example.com/images/a.jpg\n",
        "3\tMilk\tjavascript:alert(1)\n",
        "4\tMilk\t\n",
    ]

    products = list(off.parse_export(lines, "openfoodfacts", {"1", "2", "3", "4"}, EXPORT_DAY))

    assert [p.image_url for p in products] == [picture, None, None, None]
    assert products[0].as_row()[-1] == picture
    assert off.UPSERT_SQL.split("ON CONFLICT")[0].count("%s") == len(products[0].as_row())


def test_parse_export_tolerates_missing_columns_and_short_rows() -> None:
    lines = ["code\tproduct_name\tquantity\n", "123\tShampoo\n"]  # beauty export has no brands

    products = list(off.parse_export(lines, "openbeautyfacts", {"123"}, EXPORT_DAY))

    assert len(products) == 1
    assert products[0].brands is None
    assert products[0].quantity is None
    assert products[0].name_latin == "Shampoo"


def test_parse_export_handles_empty_file() -> None:
    assert list(off.parse_export([], "openfoodfacts", {"1"}, EXPORT_DAY)) == []


class FakeCursor:
    def __init__(self, rows=None) -> None:
        self.rows = rows or []
        self.executed: list[tuple[str, object]] = []

    def execute(self, sql, params=None) -> None:
        self.executed.append((sql, params))

    def executemany(self, sql, rows) -> None:
        self.executed.append((sql, list(rows)))

    def fetchall(self):
        return self.rows

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self._cursor = cursor

    def cursor(self) -> FakeCursor:
        return self._cursor


def test_load_products_upserts_in_batches() -> None:
    cursor = FakeCursor()
    products = list(off.parse_export(
        export(*(f"{code}\t\tName {code}\t\t1 kg\t\t" for code in range(1, 6))),
        "openfoodfacts", {str(code) for code in range(1, 6)}, EXPORT_DAY,
    ))

    sent = off.load_products(FakeConnection(cursor), products, batch_size=2)

    assert sent == 5
    assert [len(rows) for _, rows in cursor.executed] == [2, 2, 1]
    sql, rows = cursor.executed[0]
    assert "INSERT INTO grocery.product_external_data" in sql
    assert "ON CONFLICT (item_code, source)" in sql
    assert rows[0][:2] == (1, "openfoodfacts")


def test_product_codes_are_strings() -> None:
    cursor = FakeCursor(rows=[(7290000066318,), (80052760,)])
    assert off.product_codes(FakeConnection(cursor)) == {"7290000066318", "80052760"}


class FakeResponse:
    def __init__(self, status: int, body: bytes = b"", last_modified: str | None = None) -> None:
        self.status_code = status
        self._body = body
        self.headers = {"Last-Modified": last_modified} if last_modified else {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def iter_content(self, size: int):
        yield self._body

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.headers_sent: dict | None = None

    def get(self, url, headers=None, stream=False, timeout=None):
        self.headers_sent = headers
        return self.response


def test_download_writes_file_and_keeps_server_date(tmp_path: Path) -> None:
    path = tmp_path / "food.csv.gz"
    session = FakeSession(FakeResponse(200, b"data", "Sat, 28 Nov 2026 10:12:57 GMT"))

    assert off.download_export("https://example.test/food.csv.gz", path, session) is True

    assert path.read_bytes() == b"data"
    assert off.export_date_of(path) == date(2026, 11, 28)
    assert "If-Modified-Since" not in session.headers_sent


def test_download_skips_when_not_modified(tmp_path: Path) -> None:
    path = tmp_path / "food.csv.gz"
    path.write_bytes(b"old")
    session = FakeSession(FakeResponse(304))

    assert off.download_export("https://example.test/food.csv.gz", path, session) is False

    assert path.read_bytes() == b"old"
    assert "If-Modified-Since" in session.headers_sent


def test_failed_download_keeps_previous_file(tmp_path: Path) -> None:
    path = tmp_path / "food.csv.gz"
    path.write_bytes(b"old")

    with pytest.raises(RuntimeError):
        off.download_export("https://example.test/food.csv.gz", path, FakeSession(FakeResponse(503)))

    assert path.read_bytes() == b"old"
    assert not (tmp_path / "food.csv.gz.part").exists()
