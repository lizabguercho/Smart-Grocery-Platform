"""Pick and download the latest snapshot files from a platform that lists file names.

Cerberus, Carrefour's price site and Bina Projects all hand out a list of file
names and a way to download one by name. The selection is the same for all of
them: only names that start with the chain's own id, the latest date, the
latest file per store (see `snapshots.select_latest_daily_snapshots`).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from src.data_extraction.chain_sources import ChainSource
from src.data_extraction.data_extraction_config import (
    PRICE_FULL_FILENAME_PREFIX,
    PROMO_FULL_FILENAME_PREFIX,
    STORES_FILENAME_PREFIX,
    STORES_FULL_FILENAME_PREFIX,
)
from src.data_extraction.snapshots import (
    DailySnapshot,
    parse_price_full_filename,
    parse_promo_full_filename,
    parse_stores_filename,
    select_latest_daily_snapshots,
)

FileNameParser = Callable[[str], tuple[str, str, str] | None]
NameSelector = Callable[[list[str], ChainSource], list[str]]


class NamedFileClient(Protocol):
    """A connection to a platform that lists files by name."""

    def list_names(self) -> list[str]: ...

    def download(self, name: str, output_path: Path) -> None: ...

    def close(self) -> None: ...


def _snapshots_from_names(
    remote_names: list[str],
    parse_filename: FileNameParser,
    name_prefix: str | tuple[str, ...],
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
            (
                STORES_FILENAME_PREFIX + source.chain_id,
                STORES_FULL_FILENAME_PREFIX + source.chain_id,
            ),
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


def download_selected_files(
    *,
    client: NamedFileClient,
    source: ChainSource,
    output_dir: Path,
    select_names: NameSelector,
    file_label: str,
    max_files: int | None,
    skip_existing: bool,
) -> list[Path]:
    """List the client's files, keep the latest snapshots, download them. Closes the client."""

    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        remote_names = client.list_names()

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
            client.download(remote_name, output_path)

            downloaded_files.append(output_path)

        return downloaded_files
    finally:
        client.close()
