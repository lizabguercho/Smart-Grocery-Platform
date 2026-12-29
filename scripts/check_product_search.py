"""Check that everyday groceries, searched in Hebrew and English, list the right product first.

The groceries and what counts as right are in data/evaluation/product_search/groceries.csv:
the first result's Hebrew name must match `right` and not `wrong` (regular expressions).

Usage, against a running app:
    PYTHONPATH=. uv run python scripts/check_product_search.py --url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

GROCERIES_CSV = Path("data/evaluation/product_search/groceries.csv")
LANGUAGES = ("hebrew", "english")
TOP_RESULTS = 5
PARALLEL_SEARCHES = 4
TIMEOUT_SECONDS = 30


def is_right(name: str, grocery: dict[str, str]) -> bool:
    """Whether a product name is the grocery that was searched for."""

    if not re.search(grocery["right"], name.strip()):
        return False
    return not (grocery["wrong"] and re.search(grocery["wrong"], name))


def check(search: Callable[[str], list[str]], csv_path: Path = GROCERIES_CSV) -> bool:
    """Print a line per failed search and the totals; True when every first result is right."""

    with csv_path.open(encoding="utf-8") as file:
        groceries = list(csv.DictReader(file))
    all_right = True
    for language in LANGUAGES:
        with ThreadPoolExecutor(PARALLEL_SEARCHES) as pool:
            results = list(pool.map(search, [g[language] for g in groceries]))
        first = top = 0
        for grocery, names in zip(groceries, results, strict=True):
            right = [is_right(name, grocery) for name in names[:TOP_RESULTS]]
            first += bool(right and right[0])
            top += sum(right)
            if not (right and right[0]):
                all_right = False
                print(f"  wrong: {grocery[language]} -> {names[:3] or 'nothing found'}")
        shown = len(groceries) * TOP_RESULTS
        print(f"{language}: right product first {first}/{len(groceries)}, right in the top {TOP_RESULTS} {top}/{shown}")
    return all_right


def search_app(url: str) -> Callable[[str], list[str]]:
    """A search through a running app's /api/products."""

    def search(query: str) -> list[str]:
        with urlopen(f"{url.rstrip('/')}/api/products?{urlencode({'q': query})}", timeout=TIMEOUT_SECONDS) as response:
            return [product["item_name"] or "" for product in json.load(response)]

    return search


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True, help="Address of the running app.")
    args = parser.parse_args()
    raise SystemExit(0 if check(search_app(args.url)) else 1)


if __name__ == "__main__":
    main()
