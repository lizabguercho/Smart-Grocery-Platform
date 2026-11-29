"""Build a `GeoIndex` from an OpenStreetMap extract (`.osm.pbf`), locally.

Needs pyosmium, which is not a project dependency (only this offline step
uses it): `uv run --with osmium ...`, see scripts/geocode_stores.py.

Two passes over the file:

1. Localities: nodes tagged `place=city|town|village|hamlet`, with their
   Hebrew, English and other names.
2. Addresses (`addr:housenumber` + `addr:street`, nodes or ways) and named
   streets (`highway=*` ways), with node locations. A way's point is the
   average of its nodes. An object is given to the locality in its
   `addr:city`, or else to the nearest locality within `MAX_LOCALITY_KM`.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable
from pathlib import Path

from src.store_geocoding.geocoder import GeoIndex

LOGGER = logging.getLogger(__name__)

PLACE_TYPES = frozenset({"city", "town", "village", "hamlet"})
NAME_TAGS = ("name", "name:he", "name:en", "name:ar", "alt_name", "old_name", "alt_name:en")
STREET_NAME_TAGS = ("name", "name:he", "name:en", "alt_name", "old_name")
MAX_LOCALITY_KM = 8.0
GRID_DEGREES = 0.1  # about 11 km: a point's nearest locality is in its cell or a neighbour

PASS_LOG = "OSM pass %d: %s"
DONE_LOG = "OSM index: %d localities, %d addresses, %d streets"


def _distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


class NearestLocality:
    """Nearest locality to a point, through a coarse grid."""

    def __init__(self, localities: dict[str, tuple[float, float]]) -> None:
        self._cells: dict[tuple[int, int], list[tuple[str, tuple[float, float]]]] = {}
        for name, point in localities.items():
            self._cells.setdefault(self._cell(point), []).append((name, point))

    @staticmethod
    def _cell(point: tuple[float, float]) -> tuple[int, int]:
        return (math.floor(point[0] / GRID_DEGREES), math.floor(point[1] / GRID_DEGREES))

    def __call__(self, point: tuple[float, float]) -> str | None:
        row, col = self._cell(point)
        best: tuple[float, str] | None = None
        for d_row in (-1, 0, 1):
            for d_col in (-1, 0, 1):
                for name, place in self._cells.get((row + d_row, col + d_col), ()):
                    distance = _distance_km(point, place)
                    if distance <= MAX_LOCALITY_KM and (best is None or distance < best[0]):
                        best = (distance, name)
        return best[1] if best else None


def _tags(obj, keys: Iterable[str]) -> list[str]:
    return [obj.tags.get(key) for key in keys if obj.tags.get(key)]


def _point(obj) -> tuple[float, float] | None:
    if obj.is_node():
        return (obj.location.lat, obj.location.lon) if obj.location.valid() else None
    locations = [node.location for node in obj.nodes if node.location.valid()]
    if not locations:
        return None
    return (sum(loc.lat for loc in locations) / len(locations), sum(loc.lon for loc in locations) / len(locations))


def build_index(pbf_path: Path) -> GeoIndex:
    import osmium  # only this offline step needs it

    index = GeoIndex()
    LOGGER.info(PASS_LOG, 1, "localities")
    for obj in osmium.FileProcessor(str(pbf_path), osmium.osm.NODE).with_filter(osmium.filter.KeyFilter("place")):
        if obj.tags.get("place") in PLACE_TYPES and obj.location.valid():
            index.add_locality(_tags(obj, NAME_TAGS), (obj.location.lat, obj.location.lon))
    nearest = NearestLocality(index.localities)

    LOGGER.info(PASS_LOG, 2, "addresses and streets")
    processor = (
        osmium.FileProcessor(str(pbf_path), osmium.osm.NODE | osmium.osm.WAY)
        .with_locations()
        .with_filter(osmium.filter.KeyFilter("addr:housenumber", "highway"))
    )
    for obj in processor:
        point = _point(obj)
        if point is None:
            continue
        locality = index.locality(obj.tags.get("addr:city")) or nearest(point)
        if locality is None:
            continue
        if "addr:housenumber" in obj.tags and "addr:street" in obj.tags:
            index.add_address(locality, obj.tags["addr:street"], obj.tags["addr:housenumber"], point)
        elif obj.is_way() and "highway" in obj.tags and "name" in obj.tags:
            index.add_street(locality, _tags(obj, STREET_NAME_TAGS), point)
    LOGGER.info(DONE_LOG, len(index.localities), len(index.addresses), len(index.streets))
    return index
