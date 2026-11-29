"""Geocode every store offline and write data/reference/store_locations.csv.

Runs on a laptop, never in the daily refresh. Commit the CSV it writes; the
next deployment's `migrate` loads it into grocery.store_locations.

Inputs (both downloaded once, by hand, into data/raw/geo/, which git ignores):

- OpenStreetMap extract of Israel, from Geofabrik (~120 MB):
  https://download.geofabrik.de/asia/israel-and-palestine-latest.osm.pbf
- CBS localities list (locality code -> Hebrew and English name), from
  data.gov.il in one request, saved as CSV with the columns
  סמל_ישוב, שם_ישוב, שם_ישוב_לועזי:
  https://data.gov.il/api/3/action/datastore_search?resource_id=5c78e9fa-c2e2-4771-93ff-7f400a12f7ba&limit=5000

The store list comes from the app's read-only API (or a saved copy of it):

    uv run --with osmium python scripts/geocode_stores.py \\
        --stores https://<pc>.<tailnet>.ts.net:8444/api/stores \\
        --osm data/raw/geo/israel-and-palestine-latest.osm.pbf \\
        --localities data/raw/geo/localities.csv

Prints how many stores were placed at each precision and lists the ones that
could not be placed (their locality is unknown); those stay out of nearby
search until fixed.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.database_loader.store_locations import (
    CSV_COLUMNS,
    STORE_LOCATIONS_PATH,
)
from src.store_geocoding.geocoder import (
    GeocodedStore,
    Localities,
    StoreAddress,
    geocode,
)

LOGGER = logging.getLogger(__name__)
REQUEST_TIMEOUT_SECONDS = 30


def read_stores(source: str) -> list[StoreAddress]:
    """Stores from the app's /api/stores (a URL) or a saved JSON copy of it."""

    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            rows = json.load(response)
    else:
        rows = json.loads(Path(source).read_text(encoding="utf-8"))
    return [
        StoreAddress(int(r["chain_id"]), int(r["store_id"]), r.get("address"), r.get("city"), r.get("store_name"))
        for r in rows
    ]


def read_localities(path: Path) -> Localities:
    """The CBS list: a code column (סמל), a Hebrew name and an English (לועזי) name."""

    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = [h.strip() for h in reader.fieldnames or []]
        reader.fieldnames = headers
        code = next(h for h in headers if "סמל" in h)
        english = next((h for h in headers if "לועזי" in h), None)
        hebrew = next(h for h in headers if "שם" in h and h != english)
        by_code: dict[str, tuple[str, ...]] = {}
        for row in reader:
            value = (row.get(code) or "").strip()
            if not value.isdigit():
                continue
            names = tuple(n.strip() for n in (row.get(hebrew), row.get(english) if english else None) if n and n.strip())
            by_code[str(int(value))] = names
    return Localities(by_code)


def write_locations(path: Path, located: list[GeocodedStore]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(CSV_COLUMNS)
        for s in sorted(located, key=lambda s: (s.chain_id, s.store_id)):
            writer.writerow((s.chain_id, s.store_id, f"{s.latitude:.6f}", f"{s.longitude:.6f}", s.precision, s.source))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stores", required=True, help="URL of the app's /api/stores, or a saved JSON copy")
    parser.add_argument("--osm", required=True, type=Path, help="OpenStreetMap .osm.pbf extract")
    parser.add_argument("--localities", required=True, type=Path, help="CBS localities CSV")
    parser.add_argument("--output", type=Path, default=STORE_LOCATIONS_PATH)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    from src.store_geocoding.osm_index import build_index  # needs pyosmium

    stores = read_stores(args.stores)
    localities = read_localities(args.localities)
    index = build_index(args.osm)

    located: list[GeocodedStore] = []
    unplaced: list[StoreAddress] = []
    for store in stores:
        result = geocode(store, index, localities)
        if result:
            located.append(result)
        else:
            unplaced.append(store)
    write_locations(args.output, located)

    counts = Counter(s.precision for s in located)
    total = len(stores) or 1
    print(f"\n{len(stores)} stores -> {args.output}")
    for precision in ("address", "street", "city"):
        print(f"  {precision:8} {counts[precision]:4}  ({100 * counts[precision] / total:.0f}%)")
    print(f"  {'unplaced':8} {len(unplaced):4}")
    fuzzy = sum(1 for s in located if s.source == "osm-fuzzy")
    partial = sum(1 for s in located if s.source == "osm-partial")
    if fuzzy or partial:
        print(f"  ({fuzzy} matched a close street spelling, {partial} part of a street name)")
    for store in unplaced:
        print(f"  unplaced: chain {store.chain_id} store {store.store_id}: {store.address!r}, {store.city!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
