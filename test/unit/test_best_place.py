"""Tests for web/js/best-place.js, run by Node.js or, on a Mac without it, the system's JavaScript shell."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

MODULE = Path(__file__).resolve().parents[2] / "web" / "js" / "best-place.js"
MAC_SHELL = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
ENGINE = shutil.which("node") or (MAC_SHELL if Path(MAC_SHELL).exists() else None)

pytestmark = pytest.mark.skipif(ENGINE is None, reason="no JavaScript engine")


def run(expression: str, tmp_path: Path) -> Any:
    script = tmp_path / "check.mjs"
    out = "(globalThis.print ?? console.log)"
    script.write_text(f"{MODULE.read_text('utf-8')}\n{out}(JSON.stringify({expression}));\n", "utf-8")
    command = [ENGINE, "-m", str(script)] if ENGINE == MAC_SHELL else [ENGINE, str(script)]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=20, check=True)
    return json.loads(done.stdout)


def offer(name: str, price: float, km: float, precision: str = "address", chain: str | None = None) -> dict:
    return {"price": price, "item_code": 1,
            "store": {"store_name": name, "chain": chain or name, "distance_km": km, "precision": precision}}


def choose(tmp_path: Path, *offers: dict) -> dict:
    return run(f"choosePlace({json.dumps(list(offers))})", tmp_path)


def names(choice: dict) -> dict:
    return {key: choice[key] and choice[key]["store"]["store_name"] for key in ("best", "closest", "lowest")}


def test_best_is_the_cheapest_known_address_and_saving_is_against_the_closest(tmp_path) -> None:
    choice = choose(tmp_path, offer("near", 22.9, 0.1), offer("cheap", 16.9, 1.0), offer("mid", 19.9, 0.6))
    assert names(choice) == {"best": "cheap", "closest": "near", "lowest": None}
    assert choice["saving"] == 6
    assert choice["samePrice"] is False


def test_a_few_agorot_are_not_worth_a_long_trip(tmp_path) -> None:
    choice = choose(tmp_path, offer("far", 7.2, 2.2), offer("near", 7.35, 0.14))
    assert names(choice) == {"best": "near", "closest": "near", "lowest": "far"}
    assert choice["saving"] == 0


def test_a_store_with_a_guessed_location_is_only_the_lowest_price(tmp_path) -> None:
    choice = choose(tmp_path, offer("guessed", 15.9, 0.0, "city"), offer("cheap", 16.9, 1.0), offer("near", 20, 0.2))
    assert names(choice) == {"best": "cheap", "closest": "near", "lowest": "guessed"}


def test_the_same_price_everywhere_means_the_closest(tmp_path) -> None:
    choice = choose(tmp_path, offer("far", 7.35, 0.9), offer("near", 7.35, 0.1))
    assert names(choice) == {"best": "near", "closest": "near", "lowest": None}
    assert choice["samePrice"] is True and choice["saving"] == 0


def test_only_guessed_locations_leave_no_best(tmp_path) -> None:
    choice = choose(tmp_path, offer("guessed", 5, 1, "city"))
    assert names(choice) == {"best": None, "closest": None, "lowest": "guessed"}


def test_no_offers_is_no_choice(tmp_path) -> None:
    assert choose(tmp_path) is None


def test_growers_become_one_product_and_each_store_shows_its_lowest(tmp_path) -> None:
    rows = [{"item_code": 1, "same_product": "a"}, {"item_code": 2, "same_product": None},
            {"item_code": 3, "same_product": "a"}]
    assert [p["codes"] for p in run(f"groupProducts({json.dumps(rows)})", tmp_path)] == [[1, 3], [2]]

    stores = [{"store": {"distance_km": 1}, "prices": [{"item_code": 1, "price": 9}, {"item_code": 3, "price": 7},
                                                      {"item_code": 2, "price": 1}]},
              {"store": {"distance_km": 2}, "prices": []}]
    offers = run(f"offersFor([1, 3], {json.dumps(stores)})", tmp_path)
    assert [(o["price"], o["item_code"]) for o in offers] == [(7, 3)]


def test_each_chain_is_listed_once_with_its_best_offer(tmp_path) -> None:
    offers = [offer("a2", 5, 2, chain="a"), offer("b", 4, 3, chain="b"), offer("a-guess", 5, 0, "city", "a"), offer("a1", 5, 1, chain="a")]
    best = run(f"bestPerChain({json.dumps(offers)})", tmp_path)
    assert [o["store"]["store_name"] for o in best] == ["b", "a1"]


def store(name: str, km: float, prices: dict[int, float], precision: str = "address") -> dict:
    return {"store": {"store_name": name, "chain": name, "distance_km": km, "precision": precision},
            "prices": [{"item_code": code, "price": price} for code, price in prices.items()]}


BASKET = [{"item_code": 1, "codes": [1, 3]}, {"item_code": 2}]


def basket_place(tmp_path: Path, *stores: dict) -> dict:
    return run(f"chooseBasketPlace(priceBasket({json.dumps(BASKET)}, {json.dumps(list(stores))}))", tmp_path)


def test_basket_goes_to_a_store_with_everything_even_if_a_cheaper_one_misses_a_product(tmp_path) -> None:
    choice = basket_place(tmp_path, store("half", 0.1, {2: 1}), store("full", 1, {1: 10, 2: 5}), store("dear", 0.5, {1: 20, 2: 5}))
    assert names(choice) == {"best": "full", "closest": "dear", "lowest": None}
    assert (choice["best"]["price"], choice["saving"]) == (15, 10)


def test_basket_accepts_the_same_produce_from_another_grower(tmp_path) -> None:
    best = basket_place(tmp_path, store("other grower", 1, {3: 9, 2: 5}))["best"]["basket"]
    assert best["complete"] is True
    assert best["prices"] == [{"item_code": 1, "price": 9}, {"item_code": 2, "price": 5}]


def test_basket_without_a_complete_store_takes_the_one_missing_least(tmp_path) -> None:
    best = basket_place(tmp_path, store("one", 1, {2: 5}), store("none", 0.1, {}))["best"]["basket"]
    assert best["missing"] == [1] and best["complete"] is False
    assert basket_place(tmp_path, store("none", 0.1, {})) is None


def test_basket_request_keeps_every_item_within_the_limit(tmp_path) -> None:
    assert run(f"basketCodes({json.dumps(BASKET)})", tmp_path) == [1, 2, 3]
    assert run(f"basketCodes({json.dumps(BASKET)}, 2)", tmp_path) == [1, 2]


def test_a_reused_barcode_counts_only_in_the_chains_that_mean_this_product(tmp_path) -> None:
    rows = [{"item_code": 1, "same_product": "pepper", "only_in_chains": ["a"]},
            {"item_code": 2, "same_product": "pepper", "only_in_chains": None}]
    [product] = run(f"groupProducts({json.dumps(rows)})", tmp_path)
    assert product["sold_in"] == {"1": ["a"]}
    stores = [{"store": {"chain": chain, "distance_km": 1}, "prices": [{"item_code": code, "price": price}]}
              for chain, code, price in (("a", 1, 9), ("b", 1, 99), ("b", 2, 8))]
    offers = run(f"offersFor([1, 2], {json.dumps(stores)}, {json.dumps(product['sold_in'])})", tmp_path)
    assert [(o["store"]["chain"], o["price"]) for o in offers] == [("b", 8), ("a", 9)]
    item = {"item_code": 1, "codes": [1], "sold_in": product["sold_in"]}
    priced = run(f"priceBasket([{json.dumps(item)}], {json.dumps(stores)})", tmp_path)
    assert [s["total"] for s in priced if s["complete"]] == [9]
