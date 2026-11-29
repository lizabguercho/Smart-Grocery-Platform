"""Turn a store's address into coordinates, offline.

Inputs, both open data and read from local files (no geocoding service):

- An OpenStreetMap extract of Israel (`.osm.pbf`), read by `osm_index.py`
  into a `GeoIndex`: localities, street points and house-number points.
- The CBS localities list, mapping the locality codes some chains put in
  `<City>` (Shufersal: `2530`) to Hebrew and English names.

Streets are not filed under a town in advance (OSM rarely says which town
a street is in). Instead, the store's locality gives a centre, and the
store's street is looked for among the streets that have points within
`SEARCH_KM` of that centre, nearest first.

Matching, most precise first (`precision` in grocery.store_locations):

1. `address`: the street and house number exist near the locality.
2. `street`: the street exists near the locality (centre of its nearby part).
3. `city`: the centre of the locality.

Street names are compared after `normalize` (no punctuation, niqqud, geresh
or dashes; common abbreviations spelled out). Then, in order: the same name;
a close spelling ("Yitshak Shamir" / "Yitzhak Shamir", `source` osm-fuzzy);
one name's words all inside the other's ("Jabotinsky" / "Zeev Jabotinsky",
`source` osm-partial).
"""

from __future__ import annotations

import difflib
import math
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

FUZZY_CUTOFF = 0.85
LOCALITY_FUZZY_CUTOFF = 0.88  # town names are short: "קרית גת" and "קרית אתא" must stay apart
MAX_LOCALITY_WORDS = 3  # town names inside an address or store name: up to this many words
MIN_TOWN_NAME_LENGTH = 3  # shorter words in a store name are not taken as a town
SEARCH_KM = 10.0  # how far from a locality's centre its streets may be
STREET_SPAN_KM = 1.5  # the part of a long street that counts as "the store's"
# A point belongs to a locality if that locality's centre is the nearest one,
# or if it is this close to the centre (small villages sit inside big towns' streets).
OWN_CENTRE_KM = 2.5
GRID_DEGREES = 0.05  # ~5 km cells for finding nearby street points
MIN_PARTIAL_WORDS = 1
MIN_PARTIAL_LENGTH = 4  # a one-word partial match must be at least this long

Point = tuple[float, float]

# Abbreviations and filler words in Israeli addresses, after punctuation is gone.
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
    "תא": "תל אביב",  # ת"א once the quote is gone
}
_NIQQUD = re.compile("[֑-ׇ]")
# Quote marks join the letters around them (ת"א -> תא, ז'בוטינסקי -> זבוטינסקי, Ya'akov -> yaakov);
# other punctuation and every dash (OSM writes "תל אביב–יפו") separate words.
_QUOTES = re.compile("[\"'`׳״‘’“”]")
_PUNCTUATION = re.compile("[.,;:()\\[\\]/\\\\|\\-‐-―־]+")
_SPACES = re.compile(r"\s+")
# Hebrew is written with or without extra vowel letters: "קריית" / "קרית", "העלייה" / "העליה".
_DOUBLED_VOWEL_LETTERS = re.compile(r"(י|ו)\1+")
_HOUSE_NUMBER = re.compile(r"^(\d{1,4})[א-תa-z]?$")
_DASHES = re.compile(r"\s*[-\u2010-\u2015\u05BE]\s*")


def normalize(text: str | None) -> str:
    """Lower case, no niqqud, punctuation or dashes, abbreviations spelled out, single spaces."""

    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _NIQQUD.sub("", text).lower()
    text = _QUOTES.sub("", text)
    text = _PUNCTUATION.sub(" ", text)
    text = _DOUBLED_VOWEL_LETTERS.sub(r"\1", text)
    words = [_ABBREVIATIONS.get(word, word) for word in _SPACES.split(text.strip())]
    return " ".join(word for word in words if word)


def distance_km(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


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


def _cell(point: Point) -> tuple[int, int]:
    return (math.floor(point[0] / GRID_DEGREES), math.floor(point[1] / GRID_DEGREES))


@dataclass
class GeoIndex:
    """What the OSM extract knows.

    localities:     canonical locality name -> (lat, lon) of its place node
    locality_names: every spelling of a locality -> its canonical name
    street_points:  canonical street name -> points on it (way centres, addresses)
    street_alias:   any spelling of a street -> canonical names it may mean
    addresses:      (canonical street, house number) -> [(point, addr:city canonical or None)]
    """

    localities: dict[str, Point] = field(default_factory=dict)
    locality_names: dict[str, str] = field(default_factory=dict)
    street_points: dict[str, list[Point]] = field(default_factory=dict)
    street_alias: dict[str, set[str]] = field(default_factory=dict)
    addresses: dict[tuple[str, str], list[tuple[Point, str | None]]] = field(default_factory=dict)
    _grid: dict[tuple[int, int], set[str]] = field(default_factory=dict, repr=False)
    _locality_grid: dict[tuple[int, int], list[str]] | None = field(default=None, repr=False)

    def add_locality(self, names: Iterable[str | None], point: Point) -> str | None:
        """Record a locality; the first name is canonical. Returns the canonical name."""

        names = [n for n in names if n]
        keys = [key for key in (normalize(n) for n in names) if key]
        if not keys:
            return None
        canonical = self.locality_names.get(keys[0], keys[0])
        self.localities.setdefault(canonical, point)
        # "תל אביב–יפו" is also written "תל אביב": the part before a dash is a spelling too.
        before_dash = [normalize(_DASHES.split(n)[0]) for n in names if _DASHES.search(n)]
        for key in [*keys, *before_dash]:
            if key:
                self.locality_names.setdefault(key, canonical)
        self._locality_grid = None
        return canonical

    def locality(self, name: str | None) -> str | None:
        """The canonical name of a locality, from any of its spellings."""

        return self.locality_names.get(normalize(name))

    def add_street(self, names: Iterable[str | None], point: Point) -> str | None:
        """Record a point on a street; the first name is canonical, the others are aliases."""

        keys = [key for key in (normalize(n) for n in names) if key]
        if not keys:
            return None
        canonical = keys[0]
        self.street_points.setdefault(canonical, []).append(point)
        for alias in keys:
            self.street_alias.setdefault(alias, set()).add(canonical)
        self._grid.setdefault(_cell(point), set()).add(canonical)
        return canonical

    def add_address(self, street: str | None, number: str | None, point: Point, city: str | None = None) -> None:
        canonical = self.add_street([street], point)
        match = _HOUSE_NUMBER.match(normalize(number))
        if canonical and match:
            self.addresses.setdefault((canonical, match.group(1)), []).append((point, self.locality(city)))

    def nearest_locality(self, point: Point) -> str | None:
        """The locality whose centre is nearest to `point` (searching about 15 km around)."""

        if self._locality_grid is None:
            self._locality_grid = {}
            for name, centre in self.localities.items():
                self._locality_grid.setdefault(_cell(centre), []).append(name)
        row, col = _cell(point)
        best: tuple[float, str] | None = None
        for d_row in range(-3, 4):
            for d_col in range(-3, 4):
                for name in self._locality_grid.get((row + d_row, col + d_col), ()):
                    d = distance_km(point, self.localities[name])
                    if best is None or d < best[0]:
                        best = (d, name)
        return best[1] if best else None

    def belongs_to(self, point: Point, locality: str) -> bool:
        """Whether `point` is in `locality`: near its centre, or nearer to it than to any other."""

        return (
            distance_km(point, self.localities[locality]) <= OWN_CENTRE_KM
            or self.nearest_locality(point) == locality
        )

    def streets_near(self, centre: Point, radius_km: float = SEARCH_KM) -> set[str]:
        """Canonical names of streets with a point in the grid cells around `centre`."""

        reach = math.ceil(radius_km / (GRID_DEGREES * 111)) + 1
        row, col = _cell(centre)
        names: set[str] = set()
        for d_row in range(-reach, reach + 1):
            for d_col in range(-reach, reach + 1):
                names |= self._grid.get((row + d_row, col + d_col), set())
        return names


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
    store_name: str | None = None


@dataclass(frozen=True)
class GeocodedStore:
    chain_id: int
    store_id: int
    latitude: float
    longitude: float
    precision: str  # address / street / city
    source: str


def _centre(points: list[Point]) -> Point:
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def find_locality(store: StoreAddress, index: GeoIndex, localities: Localities) -> str | None:
    """The store's locality: from its city (name or CBS code), else a town named in the store's
    name, else a town named in its address.

    Some chains leave the city empty or "0" and write the town in the address
    ("בעלי המלאכה 3 , נתיבות") or only in the store's name ("דן דיל קריית גת",
    "קולינריק רמת גן"). A city with no exact match may still match a close
    spelling ("יקנעם עילית" / "יוקנעם עילית").
    """

    for name in localities.names_for(store.city):
        if found := index.locality(name):
            return found
    for name in localities.names_for(store.city):
        close = difflib.get_close_matches(normalize(name), list(index.locality_names), n=1, cutoff=LOCALITY_FUZZY_CUTOFF)
        if close:
            return index.locality_names[close[0]]
    # A town anywhere in the store's name, longest phrase first ("סגולה פתח תקווה": Petah Tikva).
    words = normalize(store.store_name).split()
    for size in range(min(MAX_LOCALITY_WORDS, len(words)), 0, -1):
        for start in range(len(words) - size + 1):
            phrase = " ".join(words[start:start + size])
            if len(phrase) >= MIN_TOWN_NAME_LENGTH and (found := index.locality_names.get(phrase)):
                return found
    # A town in the address: a part that is only a town ("נתניה"), or the end of a later part
    # ("בעלי המלאכה 3 , נתיבות"). Never the street part: "תל אביב 11" is a street in Haifa.
    for position, part in enumerate((store.address or "").split(",")):
        all_words = normalize(part).split()
        part_words = [w for w in all_words if not _HOUSE_NUMBER.match(w)]
        has_number = len(part_words) < len(all_words)
        if not has_number and (found := index.locality_names.get(" ".join(part_words))):
            return found
        if position == 0:
            continue
        for size in range(min(MAX_LOCALITY_WORDS, len(part_words)), 0, -1):
            if found := index.locality_names.get(" ".join(part_words[-size:])):
                return found
    return None


def _match_street(query: str, nearby: dict[str, set[str]]) -> tuple[set[str], str] | None:
    """Canonical streets that `query` names, among nearby spellings, and how it matched."""

    if query in nearby:
        return nearby[query], "osm"
    close = difflib.get_close_matches(query, list(nearby), n=1, cutoff=FUZZY_CUTOFF)
    if close:
        return nearby[close[0]], "osm-fuzzy"
    words = set(query.split())
    if len(query) >= MIN_PARTIAL_LENGTH:
        # The query's words all inside a name ("jabotinsky" in "zeev jabotinsky"), shortest name first;
        # or a name's words all inside the query ("שדרות יגאל אלון" contains "יגאל אלון").
        inside = sorted((a for a in nearby if words <= set(a.split())), key=len)
        if inside:
            return nearby[inside[0]], "osm-partial"
        containing = sorted(
            (a for a in nearby if len(a) >= MIN_PARTIAL_LENGTH and set(a.split()) <= words),
            key=len, reverse=True,
        )
        if containing:
            return nearby[containing[0]], "osm-partial"
    return None


def geocode(store: StoreAddress, index: GeoIndex, localities: Localities) -> GeocodedStore | None:
    """The best location for one store, or None if not even its locality is known."""

    locality = find_locality(store, index, localities)
    if locality is None:
        return None
    centre = index.localities[locality]

    def found(point: Point, precision: str, source: str) -> GeocodedStore:
        return GeocodedStore(store.chain_id, store.store_id, round(point[0], 6), round(point[1], 6), precision, source)

    near_names = index.streets_near(centre)
    nearby: dict[str, set[str]] = {}
    for alias, canonicals in index.street_alias.items():
        hits = canonicals & near_names
        if hits:
            nearby[alias] = hits

    # The town's own name in the street text ("הרקון הוד השרון") would match a street named after it.
    town_names = sorted((name for name, canon in index.locality_names.items() if canon == locality), key=len, reverse=True)

    def without_town(street: str) -> str:
        padded = f" {street} "
        for name in town_names:
            padded = padded.replace(f" {name} ", " ")
        return padded.strip() or street

    street_hit: tuple[Point, str] | None = None
    for candidate in parse_address(store.address):
        matched = _match_street(without_town(candidate.street), nearby)
        if matched is None:
            continue
        streets, how = matched
        if candidate.house_number:
            # OSM files the address under this locality, or (no addr:city) it lies in this locality.
            spots = [
                point
                for street in streets
                for point, city in index.addresses.get((street, candidate.house_number), ())
                if distance_km(point, centre) <= SEARCH_KM
                and (city == locality or (city is None and index.belongs_to(point, locality)))
            ]
            if spots:
                return found(min(spots, key=lambda p: distance_km(p, centre)), "address", how)
        if street_hit is None:
            points = [
                p for street in streets for p in index.street_points[street]
                if distance_km(p, centre) <= SEARCH_KM and index.belongs_to(p, locality)
            ]
            if points:
                nearest = min(points, key=lambda p: distance_km(p, centre))
                span = [p for p in points if distance_km(p, nearest) <= STREET_SPAN_KM]
                street_hit = (_centre(span), how)
    if street_hit is not None:
        return found(street_hit[0], "street", street_hit[1])
    return found(centre, "city", "osm-place")
