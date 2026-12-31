"""Load names, brands, sizes and picture addresses from Open Food Facts / Open Beauty Facts by barcode.

    uv run python -m src.database_loader.open_food_facts                 # download if changed, then load
    uv run python -m src.database_loader.open_food_facts --no-download   # load the files already on disk

On the home server:
    docker compose --profile tools run --rm --entrypoint python etl -m src.database_loader.open_food_facts

Each source publishes one export file (food ~1.5 GB, beauty ~20 MB). It is
downloaded in a single request, and only when the server's copy is newer than
ours. The rows are streamed and only barcodes present in grocery.products are
kept, then upserted into grocery.product_external_data.

The data is under the Open Database License: credit Open Food Facts wherever
it is shown (README "Data sources").
"""

from __future__ import annotations

import argparse
import csv
import gzip
import logging
import os
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path

import requests

from src.data_extraction.data_extraction_config import (
    OPEN_FOOD_FACTS_DOWNLOAD_CHUNK_BYTES,
    OPEN_FOOD_FACTS_EXPORT_URLS,
    OPEN_FOOD_FACTS_RAW_DATA_DIR,
    OPEN_FOOD_FACTS_TIMEOUT_SECONDS,
    OPEN_FOOD_FACTS_USER_AGENT,
)
from src.database_loader.connection import get_connection

LOGGER = logging.getLogger(__name__)

HEBREW_LETTERS = re.compile(r"[א-ת]")
LATIN_LETTERS = re.compile(r"[A-Za-z]")
# Only the sources' own picture servers: the web app shows these addresses as they are.
PICTURE_URL = re.compile(r"https://images\.open(?:food|beauty)facts\.org/[\w./-]+")
EXPORT_FILE_NAME = "{source}.csv.gz"
NOT_MODIFIED = 304

PRODUCT_CODES_SQL = "SELECT item_code FROM grocery.products"
UPSERT_SQL = """
INSERT INTO grocery.product_external_data (
    item_code, source, name_he, name_latin, generic_name, brands, quantity,
    product_quantity, source_last_modified, export_date, image_url, loaded_at
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
ON CONFLICT (item_code, source) DO UPDATE SET
    name_he = EXCLUDED.name_he,
    name_latin = EXCLUDED.name_latin,
    generic_name = EXCLUDED.generic_name,
    brands = EXCLUDED.brands,
    quantity = EXCLUDED.quantity,
    product_quantity = EXCLUDED.product_quantity,
    source_last_modified = EXCLUDED.source_last_modified,
    export_date = EXCLUDED.export_date,
    image_url = EXCLUDED.image_url,
    loaded_at = now()
WHERE EXCLUDED.export_date >= grocery.product_external_data.export_date
"""


@dataclass(frozen=True)
class ExternalProduct:
    item_code: int
    source: str
    name_he: str | None
    name_latin: str | None
    generic_name: str | None
    brands: str | None
    quantity: str | None
    product_quantity: float | None
    source_last_modified: datetime | None
    export_date: date
    image_url: str | None = None

    def as_row(self) -> tuple:
        return (
            self.item_code, self.source, self.name_he, self.name_latin, self.generic_name,
            self.brands, self.quantity, self.product_quantity, self.source_last_modified,
            self.export_date, self.image_url,
        )


def normalize_code(code: str | None) -> str | None:
    """Barcodes are stored as numbers in grocery.products, so leading zeros are dropped."""

    if code is None:
        return None
    digits = code.strip().lstrip("0")
    return digits if digits.isdigit() else None


def split_name(name: str | None) -> tuple[str | None, str | None]:
    """Return (Hebrew name, Latin-script name); the export gives no language code."""

    text = (name or "").strip()
    if not text:
        return None, None
    if HEBREW_LETTERS.search(text):
        return text, None
    if LATIN_LETTERS.search(text):
        return None, text
    return None, None


def _text(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value and value.strip() else None
    except ValueError:
        return None


def picture_url(value: str | None) -> str | None:
    text = (value or "").strip()
    return text if PICTURE_URL.fullmatch(text) else None


def _timestamp(value: str | None) -> datetime | None:
    seconds = _number(value)
    return datetime.fromtimestamp(seconds, tz=UTC) if seconds is not None else None


def parse_export(
    lines: Iterable[str], source: str, wanted_codes: set[str], export_date: date
) -> Iterator[ExternalProduct]:
    """Yield the export's rows whose barcode is in `wanted_codes` (normalized)."""

    csv.field_size_limit(sys.maxsize)
    reader = csv.reader(lines, delimiter="\t", quoting=csv.QUOTE_NONE)
    header = next(reader, None)
    if header is None:
        return
    index = {name: position for position, name in enumerate(header)}

    def get(row: list[str], column: str) -> str | None:
        position = index.get(column)
        return row[position] if position is not None and position < len(row) else None

    seen: set[str] = set()
    for row in reader:
        code = normalize_code(get(row, "code"))
        if code is None or code not in wanted_codes or code in seen:
            continue
        name_he, name_latin = split_name(get(row, "product_name"))
        quantity = _text(get(row, "quantity"))
        image_url = picture_url(get(row, "image_small_url"))
        if not (name_he or name_latin or quantity or image_url):
            continue
        seen.add(code)
        yield ExternalProduct(
            item_code=int(code),
            source=source,
            name_he=name_he,
            name_latin=name_latin,
            generic_name=_text(get(row, "generic_name")),
            brands=_text(get(row, "brands")),
            quantity=quantity,
            product_quantity=_number(get(row, "product_quantity")),
            source_last_modified=_timestamp(get(row, "last_modified_t")),
            export_date=export_date,
            image_url=image_url,
        )


def download_export(url: str, path: Path, session: requests.Session | None = None) -> bool:
    """Download `url` to `path` in one request if the server's copy is newer.

    Returns True when a new file was written. A failed download leaves the
    previous file untouched.
    """

    session = session or requests.Session()
    headers = {"User-Agent": OPEN_FOOD_FACTS_USER_AGENT}
    if path.exists():
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
        headers["If-Modified-Since"] = format_datetime(modified, usegmt=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    with session.get(url, headers=headers, stream=True, timeout=OPEN_FOOD_FACTS_TIMEOUT_SECONDS) as response:
        if response.status_code == NOT_MODIFIED:
            return False
        response.raise_for_status()
        try:
            with partial.open("wb") as file:
                for chunk in response.iter_content(OPEN_FOOD_FACTS_DOWNLOAD_CHUNK_BYTES):
                    file.write(chunk)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
        last_modified = response.headers.get("Last-Modified")
    partial.replace(path)
    if last_modified:
        stamp = parsedate_to_datetime(last_modified).timestamp()
        os.utime(path, (stamp, stamp))  # the file's date records the export's date
    return True


def export_date_of(path: Path) -> date:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).date()


def read_lines(path: Path) -> Iterator[str]:
    with gzip.open(path, "rt", encoding="utf-8", errors="replace", newline="") as file:
        yield from file


def load_products(connection, products: Iterable[ExternalProduct], batch_size: int = 5000) -> int:
    """Upsert the matched products; returns how many rows were sent."""

    sent = 0
    batch: list[tuple] = []
    with connection.cursor() as cursor:
        for product in products:
            batch.append(product.as_row())
            if len(batch) >= batch_size:
                cursor.executemany(UPSERT_SQL, batch)
                sent += len(batch)
                batch.clear()
        if batch:
            cursor.executemany(UPSERT_SQL, batch)
            sent += len(batch)
    return sent


def product_codes(connection) -> set[str]:
    with connection.cursor() as cursor:
        cursor.execute(PRODUCT_CODES_SQL)
        return {str(code) for (code,) in cursor.fetchall()}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Use the export files already on disk.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    with get_connection() as connection:
        codes = product_codes(connection)
        LOGGER.info("%d products to match", len(codes))
        for source, url in OPEN_FOOD_FACTS_EXPORT_URLS.items():
            path = OPEN_FOOD_FACTS_RAW_DATA_DIR / EXPORT_FILE_NAME.format(source=source)
            if not args.no_download:
                fresh = download_export(url, path)
                LOGGER.info("%s: %s", source, "downloaded" if fresh else "unchanged on the server")
            if not path.exists():
                LOGGER.warning("%s: no export file at %s, skipped", source, path)
                continue
            products = parse_export(read_lines(path), source, codes, export_date_of(path))
            loaded = load_products(connection, products)
            connection.commit()
            LOGGER.info("%s: %d products matched and saved", source, loaded)
    return 0


if __name__ == "__main__":
    sys.exit(main())
