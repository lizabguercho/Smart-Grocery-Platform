from __future__ import annotations

import gzip
import xml.etree.ElementTree as ET
from pathlib import Path

from src.data_extraction.data_extraction_config import GZIP_EXTENSION
from src.data_extraction.models import (
    CHAIN_ID_TAGS,
    SUB_CHAIN_ID_TAGS,
    Store,
    first_text,
)
from src.data_extraction.snapshots import parse_stores_filename, snapshot_date_iso


def extract_date_from_store_filename(file_path: Path) -> str:
    return snapshot_date_iso(file_path.name, parse_stores_filename)


def parse_store_file(file_path: Path) -> list[Store]:
    if file_path.name.lower().endswith(GZIP_EXTENSION):
        with gzip.open(file_path, "rt", encoding="utf-8") as xml_file:
            tree = ET.parse(xml_file)
    else:
        tree = ET.parse(file_path)

    root = tree.getroot()
    chain_id = first_text(root, CHAIN_ID_TAGS)
    chain_name = root.findtext("ChainName")
    extraction_date = extract_date_from_store_filename(file_path)
    sub_chains = root.find("SubChains")
    if sub_chains is None:
        return []

    stores = []
    for sub_chain in sub_chains.findall("SubChain"):
        sub_chain_id = first_text(sub_chain, SUB_CHAIN_ID_TAGS)
        sub_chain_name = sub_chain.findtext("SubChainName")
        stores_element = sub_chain.find("Stores")
        if stores_element is None:
            continue

        for store_element in stores_element.findall("Store"):
            stores.append(
                Store.from_xml(
                    store_element,
                    chain_id=chain_id,
                    chain_name=chain_name,
                    sub_chain_id=sub_chain_id,
                    sub_chain_name=sub_chain_name,
                    source_file=file_path.name,
                    extraction_date=extraction_date,
                )
            )
    return stores


def parse_store_files(downloaded_files: list[Path]) -> list[Store]:
    stores: list[Store] = []
    skipped_files = 0

    for file_path in downloaded_files:
        try:
            parsed = parse_store_file(file_path)
        except (gzip.BadGzipFile, ET.ParseError, OSError, ValueError) as error:
            skipped_files += 1
            print(f"Skipping unreadable file {file_path.name}: {error}", flush=True)
            continue

        if not parsed:
            skipped_files += 1
            print(f"Skipping file with no stores: {file_path.name}", flush=True)
            continue

        stores.extend(parsed)

    if skipped_files:
        print(f"Skipped {skipped_files} file(s) due to parse errors.", flush=True)

    return stores
