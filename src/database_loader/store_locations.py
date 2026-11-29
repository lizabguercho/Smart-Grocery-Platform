"""Load the committed store locations into `grocery.store_locations`.

    data/reference/store_locations.csv  (written by scripts/geocode_stores.py)

The file is the source of truth: each load replaces the table's contents in
one transaction, so a store removed from the file stops appearing in nearby
search, and readers never see a half-loaded table. migrate runs this on every
deployment, after the schema.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path

LOGGER = logging.getLogger(__name__)

STORE_LOCATIONS_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "reference" / "store_locations.csv"
)
CSV_COLUMNS = ("chain_id", "store_id", "latitude", "longitude", "precision", "source")
PRECISIONS = frozenset({"address", "street", "city"})

DELETE_SQL = "DELETE FROM grocery.store_locations"
INSERT_SQL = """
INSERT INTO grocery.store_locations (chain_id, store_id, latitude, longitude, precision, source)
VALUES (%s, %s, %s, %s, %s, %s)
"""

MISSING_LOG = "%s not found: store locations left as they are"
LOADED_LOG = "Store locations loaded: %d stores"


class StoreLocationFileError(ValueError):
    """The store locations file is not in the expected shape."""


@dataclass(frozen=True)
class StoreLocation:
    chain_id: int
    store_id: int
    latitude: float
    longitude: float
    precision: str
    source: str | None

    def as_row(self) -> tuple[int, int, float, float, str, str | None]:
        return (self.chain_id, self.store_id, self.latitude, self.longitude, self.precision, self.source)


def _parse_row(line_number: int, row: dict[str, str]) -> StoreLocation:
    try:
        location = StoreLocation(
            chain_id=int(row["chain_id"]),
            store_id=int(row["store_id"]),
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            precision=row["precision"].strip(),
            source=(row.get("source") or "").strip() or None,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise StoreLocationFileError(f"line {line_number}: {error}") from error
    if location.precision not in PRECISIONS:
        raise StoreLocationFileError(f"line {line_number}: unknown precision {location.precision!r}")
    if not (-90 <= location.latitude <= 90 and -180 <= location.longitude <= 180):
        raise StoreLocationFileError(f"line {line_number}: coordinates out of range")
    return location


def read_store_locations(path: Path) -> list[StoreLocation]:
    """Read and check every row; one bad row fails the whole file."""

    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or tuple(reader.fieldnames) != CSV_COLUMNS:
            raise StoreLocationFileError(f"expected columns {', '.join(CSV_COLUMNS)}")
        locations = [_parse_row(number, row) for number, row in enumerate(reader, start=2)]
    keys = [(location.chain_id, location.store_id) for location in locations]
    if len(keys) != len(set(keys)):
        raise StoreLocationFileError("a store appears more than once")
    return locations


def load_store_locations(connection, path: Path = STORE_LOCATIONS_PATH) -> int | None:
    """Replace the table with the file's rows. Returns the count, or None if there is no file."""

    if not path.is_file():
        LOGGER.info(MISSING_LOG, path)
        return None
    locations = read_store_locations(path)
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(DELETE_SQL)
        if locations:
            cursor.executemany(INSERT_SQL, [location.as_row() for location in locations])
    LOGGER.info(LOADED_LOG, len(locations))
    return len(locations)
