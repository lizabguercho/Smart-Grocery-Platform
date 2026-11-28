"""PriceFull, Stores, and PromoFull downloader for chains on the laibcatalog HTTP API.

Victory and Mahsanei HaShuk publish here. The chain id selects the chain (the
`edi` parameter) and is the folder its files are downloaded from.
"""

from __future__ import annotations

from pathlib import Path

import requests

from src.data_extraction.chain_sources import ChainSource
from src.data_extraction.data_extraction_config import (
    DOWNLOAD_CHUNK_SIZE_BYTES,
    LAIBCATALOG_API_TIMEOUT_SECONDS,
    LAIBCATALOG_BASE_URL,
    LAIBCATALOG_BRANCH_NUMBER_KEY,
    LAIBCATALOG_DOWNLOAD_PATH_PREFIX,
    LAIBCATALOG_DOWNLOAD_TIMEOUT_SECONDS,
    LAIBCATALOG_EDI_PARAM,
    LAIBCATALOG_FILE_DATE_KEY,
    LAIBCATALOG_FILE_NAME_KEY,
    LAIBCATALOG_FILE_TYPE_KEY,
    LAIBCATALOG_FILES_API_PATH,
    LAIBCATALOG_PRICE_FULL_FILE_TYPE,
    LAIBCATALOG_PROMO_FULL_FILE_TYPE,
    LAIBCATALOG_STORES_FILE_TYPE,
    PRICE_FULL_FILE_LABEL,
    PROMO_FULL_FILE_LABEL,
    SKIP_EXISTING_DOWNLOADS,
    STORES_FILE_LABEL,
)
from src.data_extraction.snapshots import DailySnapshot, select_latest_daily_snapshots
from src.etl.constants import DEFAULT_MAX_FILES


def _list_files_by_type(source: ChainSource, file_type: str) -> list[dict]:
    """Return the chain's API entries whose ``fileType`` matches ``file_type``."""
    response = requests.get(
        f"{LAIBCATALOG_BASE_URL}{LAIBCATALOG_FILES_API_PATH}",
        params={LAIBCATALOG_EDI_PARAM: source.chain_id},
        timeout=LAIBCATALOG_API_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    files = response.json()
    matched_files = []
    for entry in files:
        entry_type = str(entry.get(LAIBCATALOG_FILE_TYPE_KEY, "")).lower()
        if entry_type == file_type:
            matched_files.append(entry)

    return matched_files


def list_price_full_files(source: ChainSource) -> list[dict]:
    """Return all PriceFull file entries of the chain."""
    return _list_files_by_type(source, LAIBCATALOG_PRICE_FULL_FILE_TYPE)


def list_store_files(source: ChainSource) -> list[dict]:
    """Return all Stores file entries of the chain."""
    return _list_files_by_type(source, LAIBCATALOG_STORES_FILE_TYPE)


def list_promo_full_files(source: ChainSource) -> list[dict]:
    """Return all PromoFull file entries of the chain."""
    return _list_files_by_type(source, LAIBCATALOG_PROMO_FULL_FILE_TYPE)


def _snapshots_from_entries(
    entries: list[dict],
) -> list[DailySnapshot[dict]]:
    snapshots: list[DailySnapshot[dict]] = []
    for entry in entries:
        file_date = entry.get(LAIBCATALOG_FILE_DATE_KEY) or ""
        if " " not in file_date:
            continue

        date_text, time_text = file_date.split(" ", 1)
        store_id = entry.get(LAIBCATALOG_BRANCH_NUMBER_KEY)
        if store_id is None:
            continue

        snapshots.append(
            DailySnapshot(
                store_id=str(store_id),
                date=date_text,
                time=time_text,
                payload=entry,
            )
        )
    return snapshots


def select_latest_daily_snapshot_entries(
    entries: list[dict],
) -> list[dict]:
    """Keep the latest file per store for the latest available date."""
    selected = select_latest_daily_snapshots(_snapshots_from_entries(entries))
    return [snapshot.payload for snapshot in selected]


def _download_selected_files(
    *,
    source: ChainSource,
    entries: list[dict],
    output_dir: Path,
    file_label: str,
    max_files: int | None,
    skip_existing: bool,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    selected_files = select_latest_daily_snapshot_entries(entries)

    if max_files is not None:
        selected_files = selected_files[:max_files]

    print(
        f"Found {len(selected_files)} {file_label} file(s) to download.",
        flush=True,
    )

    downloaded_files: list[Path] = []

    for entry in selected_files:
        remote_name = entry[LAIBCATALOG_FILE_NAME_KEY]
        output_path = output_dir / remote_name

        if skip_existing and output_path.exists():
            print(f"Skipping existing file: {output_path.name}", flush=True)
            downloaded_files.append(output_path)
            continue

        download_url = (
            f"{LAIBCATALOG_BASE_URL}{LAIBCATALOG_DOWNLOAD_PATH_PREFIX}"
            f"/{source.chain_id}/{remote_name}"
        )
        print(f"Downloading {remote_name}...", flush=True)

        with requests.get(
            download_url,
            timeout=LAIBCATALOG_DOWNLOAD_TIMEOUT_SECONDS,
            stream=True,
        ) as response:
            response.raise_for_status()
            with output_path.open("wb") as file:
                for chunk in response.iter_content(
                    chunk_size=DOWNLOAD_CHUNK_SIZE_BYTES
                ):
                    if chunk:
                        file.write(chunk)

        downloaded_files.append(output_path)

    return downloaded_files


def download_price_full_files(
    source: ChainSource,
    *,
    max_files: int | None = DEFAULT_MAX_FILES,
    skip_existing: bool = SKIP_EXISTING_DOWNLOADS,
) -> list[Path]:
    """Download PriceFull `.gz` files into the source's PriceFull folder.

    Selects the latest snapshot per store for the latest available date.
    ``max_files`` limits how many stores are downloaded (development use).
    """
    return _download_selected_files(
        source=source,
        entries=list_price_full_files(source),
        output_dir=source.price_full_dir,
        file_label=PRICE_FULL_FILE_LABEL,
        max_files=max_files,
        skip_existing=skip_existing,
    )


def download_store_files(
    source: ChainSource,
    *,
    max_files: int | None = DEFAULT_MAX_FILES,
    skip_existing: bool = SKIP_EXISTING_DOWNLOADS,
) -> list[Path]:
    """Download Stores `.gz` files into the source's Stores folder.

    Selects the latest snapshot per store for the latest available date.
    ``max_files`` limits how many files are downloaded (development use).
    """
    return _download_selected_files(
        source=source,
        entries=list_store_files(source),
        output_dir=source.stores_dir,
        file_label=STORES_FILE_LABEL,
        max_files=max_files,
        skip_existing=skip_existing,
    )


def download_promo_full_files(
    source: ChainSource,
    *,
    max_files: int | None = DEFAULT_MAX_FILES,
    skip_existing: bool = SKIP_EXISTING_DOWNLOADS,
) -> list[Path]:
    """Download PromoFull `.gz` files into the source's PromoFull folder.

    Selects the latest snapshot per store for the latest available date.
    ``max_files`` limits how many stores are downloaded (development use).
    """
    return _download_selected_files(
        source=source,
        entries=list_promo_full_files(source),
        output_dir=source.promo_full_dir,
        file_label=PROMO_FULL_FILE_LABEL,
        max_files=max_files,
        skip_existing=skip_existing,
    )
