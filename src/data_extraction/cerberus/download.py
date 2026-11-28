"""PriceFull, Stores, and PromoFull downloader for chains on the Cerberus portal.

Every function takes the chain's `ChainSource`: its portal account, chain id
and raw-data folders. A chain's listing can hold files of another chain or
from years ago (Keshet Teamim lists a 2024 file of chain 7290055700007,
Yochananof lists 2024 files next to today's), so only names that start with
the chain's own id are considered, and only the latest date is kept.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from src.data_extraction.cerberus.portal import PublishedPricesPortal
from src.data_extraction.chain_sources import ChainSource
from src.data_extraction.data_extraction_config import (
    PRICE_FULL_FILE_LABEL,
    PRICE_FULL_FILENAME_PREFIX,
    PROMO_FULL_FILE_LABEL,
    PROMO_FULL_FILENAME_PREFIX,
    SKIP_EXISTING_DOWNLOADS,
    STORES_FILE_LABEL,
    STORES_FILENAME_PREFIX,
)
from src.data_extraction.snapshots import (
    DailySnapshot,
    parse_price_full_filename,
    parse_promo_full_filename,
    parse_stores_filename,
    select_latest_daily_snapshots,
)
from src.etl.constants import DEFAULT_MAX_FILES

FileNameParser = Callable[[str], tuple[str, str, str] | None]


def _connect(source: ChainSource) -> PublishedPricesPortal:
    portal = PublishedPricesPortal(username=source.portal_username)
    portal.login()
    return portal


def _snapshots_from_names(
    remote_names: list[str],
    parse_filename: FileNameParser,
    name_prefix: str,
) -> list[DailySnapshot[str]]:
    snapshots: list[DailySnapshot[str]] = []
    for name in remote_names:
        if not name.lower().startswith(name_prefix):
            continue
        fields = parse_filename(name)
        if fields is None:
            continue

        store_id, date, time = fields
        snapshots.append(
            DailySnapshot(
                store_id=store_id,
                date=date,
                time=time,
                payload=name,
            )
        )
    return snapshots


def select_latest_daily_snapshot_names(
    remote_names: list[str], source: ChainSource
) -> list[str]:
    """Keep the chain's latest PriceFull file per store for the latest available date."""
    selected = select_latest_daily_snapshots(
        _snapshots_from_names(
            remote_names,
            parse_price_full_filename,
            PRICE_FULL_FILENAME_PREFIX + source.chain_id,
        )
    )
    return [snapshot.payload for snapshot in selected]


def select_latest_daily_store_snapshot_names(
    remote_names: list[str], source: ChainSource
) -> list[str]:
    """Keep the chain's latest Stores file per store for the latest available date."""
    selected = select_latest_daily_snapshots(
        _snapshots_from_names(
            remote_names,
            parse_stores_filename,
            STORES_FILENAME_PREFIX + source.chain_id,
        )
    )
    return [snapshot.payload for snapshot in selected]


def select_latest_daily_promo_full_snapshot_names(
    remote_names: list[str], source: ChainSource
) -> list[str]:
    """Keep the chain's latest PromoFull file per store for the latest available date.

    The source's skipped stores (Rami Levy's 039) are dropped before date
    selection so their incompatible files cannot become the latest date.
    """
    snapshots = [
        snapshot
        for snapshot in _snapshots_from_names(
            remote_names,
            parse_promo_full_filename,
            PROMO_FULL_FILENAME_PREFIX + source.chain_id,
        )
        if not source.skips_promo_store(snapshot.store_id)
    ]
    selected = select_latest_daily_snapshots(snapshots)
    return [snapshot.payload for snapshot in selected]


def _download_selected_files(
    *,
    source: ChainSource,
    output_dir: Path,
    select_names: Callable[[list[str], ChainSource], list[str]],
    file_label: str,
    max_files: int | None,
    skip_existing: bool,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    portal = _connect(source)

    try:
        remote_names = portal.list_names()

        selected_files = select_names(remote_names, source)
        if max_files is not None:
            selected_files = selected_files[:max_files]

        print(
            f"Found {len(selected_files)} {file_label} file(s) to download.",
            flush=True,
        )

        downloaded_files: list[Path] = []

        for remote_name in selected_files:
            output_path = output_dir / Path(remote_name).name

            if skip_existing and output_path.exists():
                print(f"Skipping existing file: {output_path.name}", flush=True)
                downloaded_files.append(output_path)
                continue

            print(f"Downloading {output_path.name}...", flush=True)
            portal.download(remote_name, output_path)

            downloaded_files.append(output_path)

        return downloaded_files
    finally:
        portal.close()


def download_price_full_files(
    source: ChainSource,
    *,
    max_files: int | None = DEFAULT_MAX_FILES,
    skip_existing: bool = SKIP_EXISTING_DOWNLOADS,
) -> list[Path]:
    """Download PriceFull `.gz` files into the source's PriceFull folder."""
    return _download_selected_files(
        source=source,
        output_dir=source.price_full_dir,
        select_names=select_latest_daily_snapshot_names,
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
    """Download Stores files into the source's Stores folder."""
    return _download_selected_files(
        source=source,
        output_dir=source.stores_dir,
        select_names=select_latest_daily_store_snapshot_names,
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
    """Download PromoFull `.gz` files into the source's PromoFull folder."""
    return _download_selected_files(
        source=source,
        output_dir=source.promo_full_dir,
        select_names=select_latest_daily_promo_full_snapshot_names,
        file_label=PROMO_FULL_FILE_LABEL,
        max_files=max_files,
        skip_existing=skip_existing,
    )
