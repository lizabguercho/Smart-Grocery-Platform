"""Build a `GeoIndex` from an OpenStreetMap extract (`.osm.pbf`), locally.

Needs pyosmium, which is not a project dependency (only this offline step
uses it): `uv run --with osmium ...`, see scripts/geocode_stores.py.

Two passes over the file (about a minute for Israel):

1. Localities: nodes tagged `place=city|town|village|hamlet`, with their
   Hebrew, English and other names.
2. Addresses (`addr:housenumber` + `addr:street`, nodes or ways) and named
   streets (`highway=*` ways), with node locations. A way's point is the
   average of its nodes. Streets are not filed under a town here: the
   geocoder looks for them around the store's locality.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from pathlib import Path

from src.store_geocoding.geocoder import GeoIndex, Point

LOGGER = logging.getLogger(__name__)

PLACE_TYPES = frozenset({"city", "town", "village", "hamlet"})
NAME_TAGS = ("name", "name:he", "name:en", "name:ar", "alt_name", "old_name", "alt_name:en")
STREET_NAME_TAGS = ("name", "name:he", "name:en", "alt_name", "old_name", "alt_name:he", "alt_name:en")

PASS_LOG = "OSM pass %d: %s"
DONE_LOG = "OSM index: %d localities, %d house numbers, %d streets"


def _tags(obj, keys: Iterable[str]) -> list[str]:
    return [obj.tags.get(key) for key in keys if obj.tags.get(key)]


def _point(obj) -> Point | None:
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
        if "addr:housenumber" in obj.tags and "addr:street" in obj.tags:
            index.add_address(obj.tags["addr:street"], obj.tags["addr:housenumber"], point, obj.tags.get("addr:city"))
        elif obj.is_way() and "highway" in obj.tags and "name" in obj.tags:
            index.add_street(_tags(obj, STREET_NAME_TAGS), point)
    LOGGER.info(DONE_LOG, len(index.localities), len(index.addresses), len(index.street_points))
    return index
