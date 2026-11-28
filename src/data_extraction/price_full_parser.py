from __future__ import annotations

import gzip
import xml.etree.ElementTree as ET
from pathlib import Path

from src.data_extraction.snapshots import parse_price_full_filename, snapshot_date_iso

from .models import (
    CHAIN_ID_TAGS,
    STORE_ID_TAGS,
    SUB_CHAIN_ID_TAGS,
    FileMetadata,
    PriceFullProduct,
    first_text,
)


def extract_date_from_filename(file_path: Path) -> str:
    """Return the ISO snapshot date of a PriceFull file name (long or short shape)."""

    return snapshot_date_iso(file_path.name, parse_price_full_filename)


def parse_price_full_files(downloaded_files: list[Path]) -> list[PriceFullProduct]:
    products = []
    skipped_files = 0

    for file_path in downloaded_files:
        try:
            with gzip.open(file_path, "rt", encoding="utf-8") as xml_file:
                tree = ET.parse(xml_file)
                root = tree.getroot()
            extraction_date = extract_date_from_filename(file_path)
        except (gzip.BadGzipFile, ET.ParseError, OSError, ValueError) as error:
            skipped_files += 1
            print(f"Skipping unreadable file {file_path.name}: {error}", flush=True)
            continue

        file_metadata = FileMetadata(
            store_id=first_text(root, STORE_ID_TAGS),
            chain_id=first_text(root, CHAIN_ID_TAGS),
            sub_chain_id=first_text(root, SUB_CHAIN_ID_TAGS),
            extraction_date=extraction_date,
            source_file=file_path.name,
        )

        items = root.find("Items")

        if items is None:
            skipped_files += 1
            print(f"Skipping file with no items: {file_path.name}", flush=True)
            continue

        for item in items:
            products.append(
                PriceFullProduct.from_xml(
                    item=item,
                    file_metadata=file_metadata,
                )
            )

    if skipped_files:
        print(f"Skipped {skipped_files} file(s) due to parse errors.", flush=True)

    return products
