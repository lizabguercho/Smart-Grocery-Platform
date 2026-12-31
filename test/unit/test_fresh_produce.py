"""Tests for putting fresh fruit and vegetables first in the web search."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from src.agent_platform.grocery import fresh_produce
from src.agent_platform.grocery.product_search import (
    localize_search_terms,
    product_by_code,
    search_products_with_prices,
)
from test.unit.conftest import FakeGroceryDatabase

JS = Path(__file__).resolve().parents[2] / "web" / "js" / "produce.js"
MAC_SHELL = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
ENGINE = shutil.which("node") or (MAC_SHELL if Path(MAC_SHELL).exists() else None)
SHUFERSAL, RAMI_LEVY, VICTORY = 7290027600007, 7290058140886, 7290696200003


def search(query: str):
    return fresh_produce.fresh_produce_search(localize_search_terms(query))


@pytest.mark.parametrize("query", ["pepper", "peach", "plums", "cherry", "potatoes", "red pepper", "kiwi", "תפוח", 'תפו"א', "בננות"])
def test_a_plain_fruit_or_vegetable_is_a_fresh_search(query: str) -> None:
    assert search(query) is not None


@pytest.mark.parametrize(
    "query", ["milk", "orange juice", "tomato paste", "black pepper", "פלפל שחור", "רסק עגבניות", "מנגו מיובש", "חלב", "3%"]
)
def test_other_searches_are_left_alone(query: str) -> None:
    assert search(query) is None


def test_the_other_words_must_be_in_the_name() -> None:
    start, _, _, others = search("red pepper")
    assert others == ["%אדום%"]
    assert re.search(start, "פלפל אדום")
    assert not re.search(start, "רצועות פלפל אדום")


def row(code: int, name: str, *prices: tuple[int, float, str]) -> tuple:
    return (code, name, None, None, None, [list(price) for price in prices])


def test_a_chain_that_uses_the_barcode_for_something_else_does_not_count() -> None:
    pepper = row(91, "פלפל אדום", (SHUFERSAL, 11.9, "פלפל אדום ישראל"), (RAMI_LEVY, 4.9, "רחפן שלט עם מצלמה"),
                 (VICTORY, 7.9, "פלפל ירוק"))
    assert fresh_produce.price_where_named_so(pepper) == (91, "פלפל אדום", None, None, 11.9, [(SHUFERSAL, 11.9)])
    assert fresh_produce.price_where_named_so(row(91, "פלפל אדום", (RAMI_LEVY, 4.9, "רחפן"))) is None
    assert fresh_produce.price_where_named_so(row(1, "חלב 3%", (SHUFERSAL, 6.9, "חלב 3%"))) is None


def test_growers_are_counted_together_and_fresh_comes_before_packets() -> None:
    fresh = [row(1, "פלפל צהוב", (SHUFERSAL, 9, "פלפל צהוב")), row(2, "פלפל אדום", (SHUFERSAL, 8, "פלפל אדום")),
             row(3, "פלפל אדום ארוז", (RAMI_LEVY, 7, "פלפל אדום ארוז"))]
    database = FakeGroceryDatabase(rows={
        "product_chain_names": fresh, "translate(p.item_name": [(9, "פלפל קלוי", None, None, 5, [[SHUFERSAL, 5], [RAMI_LEVY, 6]])]})
    found = asyncio.run(search_products_with_prices(database, "pepper", 30))
    assert [r[0] for r in found] == [2, 3, 1, 9]


def test_packaged_products_keep_a_share_of_the_list() -> None:
    fresh = [row(code, f"פלפל סוג{code}", (SHUFERSAL, 9, "פלפל")) for code in range(1, 60)]
    packets = [(code, "פלפל קלוי", None, None, 5, []) for code in range(100, 130)]
    database = FakeGroceryDatabase(rows={"product_chain_names": fresh, "translate(p.item_name": packets})
    found = [r[0] for r in asyncio.run(search_products_with_prices(database, "pepper", 30))]
    assert (len(found), sum(code < 100 for code in found)) == (30, 20)


@pytest.mark.skipif(ENGINE is None, reason="no JavaScript engine")
def test_the_drawings_and_the_search_hold_the_same_words(tmp_path) -> None:
    script = tmp_path / "words.mjs"
    script.write_text(f"{JS.read_text('utf-8')}\n(globalThis.print ?? console.log)"
                      "(JSON.stringify([[...BY_WORD.keys()], PROCESSED.source]));\n", "utf-8")
    command = [ENGINE, "-m", str(script)] if ENGINE == MAC_SHELL else [ENGINE, str(script)]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=20, check=True)
    drawn, processed = json.loads(done.stdout)
    searched = {spelling.replace("תפוח אדמה", "תפוחאדמה").split()[0] for group in fresh_produce.PRODUCE for spelling in group}
    assert set(drawn) == searched
    assert processed == fresh_produce.PROCESSED


def test_a_barcode_lookup_leaves_out_the_chain_that_sells_something_else() -> None:
    database = FakeGroceryDatabase(rows={
        "product_chain_names": [row(91, "פלפל אדום", (SHUFERSAL, 11.9, "פלפל אדום"), (RAMI_LEVY, 4.9, "רחפן"))],
        "WHERE p.item_code": [(91, "פלפל אדום", None, None, 4.9, [[SHUFERSAL, 11.9], [RAMI_LEVY, 4.9]])]})
    found = asyncio.run(product_by_code(database, 91))
    assert (found[4], found[5]) == (11.9, [(SHUFERSAL, 11.9)])
