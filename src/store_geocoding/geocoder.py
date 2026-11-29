"""Turn a store's address into coordinates, offline.

Inputs, both open data and read from local files (no geocoding service):

- An OpenStreetMap extract of Israel (`.osm.pbf`), read by `osm_index.py`
  into a `GeoIndex`: addresses, streets and localities with coordinates.
- The CBS localities list, mapping the locality codes some chains put in
  `<City>` (Shufersal: `2530`) to Hebrew and English names.

Matching, most precise first (`precision` in grocery.store_locations):

1. `address`: the store's street and house number exist in that locality.
2. `street`: the street exists in that locality (centre of its known points).
3. `city`: the centre of the locality.

Street names are compared after `normalize` (no punctuation, niqqud or
geresh; common abbreviations spelled out). A street that does not match
exactly may match a close spelling in the same locality ("Yitshak Shamir" /
"Yitzhak Shamir"); the result says so in `source`.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

FUZZY_CUTOFF = 0.85

# Abbreviations and filler words in Israeli addresses, after punctuation is gone.
# Keys and values are already normalized (no geresh, lower case).
_ABBREVIATIONS = {
    "שד": "שדרות",
    "רח": "",
    "רחוב": "",
    "st": "",
    "street": "",
    "str": "",
    "rd": "road",
    "ave": "avenue",
    "blvd": "boulevard",
    "sd": "sderot",
}
_NIQQUD = re.compile(r"[֑-ׇ]")
_PUNCTUATION = re.compile(r"[\"'`׳״.,;:()\[\]/\\-]+")
_SPACES = re.compile(r"\s+")
_HOUSE_NUMBER = re.compile(r"^(\d{1,4})[א-תa-z]?$")


def normalize(text: str | None) -> str:
    """Lower case, no niqqud or punctuation, abbreviations spelled out, single spaces."""

    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _NIQQUD.sub("", text).lower()
    text = _PUNCTUATION.sub(" ", text)
    words = [_ABBREVIATIONS.get(word, word) for word in _SPACES.split(text.strip())]
    return " ".join(word for word in words if word)


@dataclass(frozen=True)
class ParsedAddress:
    street: str  # normalized
    house_number: str | None


def parse_address(address: str | None) -> list[ParsedAddress]:
    """Candidate (street, number) readings of a free-text address, best first.

    Each comma-separated part is a candidate ("שדרות יגאל אלון ,מרכז ביג, בית שמש"
    gives "שדרות יגאל אלון", "מרכז ביג", "בית שמש"). The house number is the
    first word that is a number (with an optional letter: "12א").
    """

    if not address:
        return []
    candidates: list[ParsedAddress] = []
    for part in address.split(","):
        words = normalize(part).split()
        number = next((m.group(1) for w in words if (m := _HOUSE_NUMBER.match(w))), None)
        street = " ".join(w for w in words if not _HOUSE_NUMBER.match(w))
        if street:
            candidates.append(ParsedAddress(street=street, house_number=number))
    return candidates


@dataclass
class GeoIndex:
    """What the OSM extract knows, keyed by normalized locality and street names.

    localities:  canonical locality name -> (lat, lon) of the place node
    locality_names: every spelling of a locality -> its canonical name
    addresses:   (locality, street, house number) -> (lat, lon)
    streets:     (locality, street) -> list of points on or along the street
    street_alias: (locality, other spelling) -> canonical street name (OSM `name`)
    """

    localities: dict[str, tuple[float, float]] = field(default_factory=dict)
    locality_names: dict[str, str] = field(default_factory=dict)
    addresses: dict[tuple[str, str, str], tuple[float, float]] = field(default_factory=dict)
    streets: dict[tuple[str, str], list[tuple[float, float]]] = field(default_factory=dict)
    street_alias: dict[tuple[str, str], str] = field(default_factory=dict)
    _streets_by_locality: dict[str, list[str]] = field(default_factory=dict, repr=False)

    def add_locality(self, names: Iterable[str | None], point: tuple[float, float]) -> str | None:
        """Record a locality; the first name is canonical. Returns the canonical name."""

        keys = [key for key in (normalize(n) for n in names) if key]
        if not keys:
            return None
        canonical = self.locality_names.get(keys[0], keys[0])
        self.localities.setdefault(canonical, point)
        for key in keys:
            self.locality_names.setdefault(key, canonical)
        return canonical

    def locality(self, name: str | None) -> str | None:
        """The canonical name of a locality, from any of its spellings."""

        return self.locality_names.get(normalize(name))

    def add_street(self, locality: str, names: Iterable[str | None], point: tuple[float, float]) -> None:
        """Record a point on a street; the first name is canonical, the others are aliases."""

        keys = [normalize(n) for n in names if normalize(n)]
        if not keys or not locality:
            return
        canonical = keys[0]
        self.streets.setdefault((locality, canonical), []).append(point)
        for alias in keys:
            self.street_alias.setdefault((locality, alias), canonical)
        self._streets_by_locality.pop(locality, None)

    def add_address(self, locality: str, street: str | None, number: str | None, point: tuple[float, float]) -> None:
        street_key = normalize(street)
        match = _HOUSE_NUMBER.match(normalize(number))
        if not locality or not street_key:
            return
        self.add_street(locality, [street], point)
        if match:
            self.addresses.setdefault((locality, street_key, match.group(1)), point)

    def street_names(self, locality: str) -> list[str]:
        if locality not in self._streets_by_locality:
            self._streets_by_locality[locality] = sorted(
                alias for (loc, alias) in self.street_alias if loc == locality
            )
        return self._streets_by_locality[locality]


@dataclass(frozen=True)
class Localities:
    """CBS locality code -> its names (Hebrew, English)."""

    by_code: Mapping[str, tuple[str, ...]]

    def names_for(self, city: str | None) -> list[str]:
        """Every name the store's `city` may refer to: the code's names, or the text itself."""

        if not city or not city.strip():
            return []
        city = city.strip()
        if city.isdigit():
            return list(self.by_code.get(str(int(city)), ()))
        return [city]


@dataclass(frozen=True)
class StoreAddress:
    chain_id: int
    store_id: int
    address: str | None
    city: str | None


@dataclass(frozen=True)
class GeocodedStore:
    chain_id: int
    store_id: int
    latitude: float
    longitude: float
    precision: str  # address / street / city
    source: str


def _centre(points: list[tuple[float, float]]) -> tuple[float, float]:
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def _resolve_street(index: GeoIndex, locality: str, street: str) -> tuple[str, bool] | None:
    """Canonical street name in this locality, and whether it took a fuzzy match."""

    if (locality, street) in index.street_alias:
        return index.street_alias[(locality, street)], False
    close = difflib.get_close_matches(street, index.street_names(locality), n=1, cutoff=FUZZY_CUTOFF)
    if close:
        return index.street_alias[(locality, close[0])], True
    return None


def geocode(store: StoreAddress, index: GeoIndex, localities: Localities) -> GeocodedStore | None:
    """The best location for one store, or None if not even its locality is known."""

    locality_keys = list(dict.fromkeys(
        key for key in (index.locality(n) for n in localities.names_for(store.city)) if key
    ))
    if not locality_keys:
        return None
    candidates = parse_address(store.address)

    def found(point: tuple[float, float], precision: str, source: str) -> GeocodedStore:
        return GeocodedStore(store.chain_id, store.store_id, round(point[0], 6), round(point[1], 6), precision, source)

    street_hit: tuple[tuple[float, float], str] | None = None
    for locality in locality_keys:
        for candidate in candidates:
            resolved = _resolve_street(index, locality, candidate.street)
            if resolved is None:
                continue
            street, fuzzy = resolved
            tag = "osm-fuzzy" if fuzzy else "osm"
            if candidate.house_number and (locality, street, candidate.house_number) in index.addresses:
                return found(index.addresses[(locality, street, candidate.house_number)], "address", tag)
            if street_hit is None:
                street_hit = (_centre(index.streets[(locality, street)]), tag)
    if street_hit is not None:
        return found(street_hit[0], "street", street_hit[1])
    return found(index.localities[locality_keys[0]], "city", "osm-place")
