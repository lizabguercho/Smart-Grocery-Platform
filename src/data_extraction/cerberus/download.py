"""PriceFull, Stores, and PromoFull downloader for chains on the Cerberus portal.

Every function takes the chain's `ChainSource`: its portal account, chain id
and raw-data folders. A chain's listing can hold files of another chain or
from years ago (Keshet Teamim lists a 2024 file of chain 7290055700007,
Yochananof lists 2024 files next to today's), so only names that start with
the chain's own id are considered, and only the latest date is kept
(`src/data_extraction/named_files.py`).
"""

from __future__ import annotations

from pathlib import Path

from src.data_extraction.cerberus.portal import PublishedPricesPortal
from src.data_extraction.chain_sources import ChainSource
from src.data_extraction.data_extraction_config import (
    PRICE_FULL_FILE_LABEL,
    PROMO_FULL_FILE_LABEL,
    SKIP_EXISTING_DOWNLOADS,
    STORES_FILE_LABEL,
)
from src.data_extraction.named_files import (
    NameSelector,
    download_selected_files,
    select_latest_daily_promo_full_snapshot_names,
    select_latest_daily_snapshot_names,
    select_latest_daily_store_snapshot_names,
)
from src.etl.constants import DEFAULT_MAX_FILES

__all__ = [
    "download_price_full_files",
    "download_promo_full_files",
    "download_store_files",
    "select_latest_daily_promo_full_snapshot_names",
    "select_latest_daily_snapshot_names",
    "select_latest_daily_store_snapshot_names",
]


def _connect(source: ChainSource) -> PublishedPricesPortal:
    portal = PublishedPricesPortal(username=source.portal_username)
    portal.login()
    return portal


def _download(
    source: ChainSource,
    output_dir: Path,
    select_names: NameSelector,
    file_label: str,
    max_files: int | None,
    skip_existing: bool,
) -> list[Path]:
    return download_selected_files(
        client=_connect(source),
        source=source,
        output_dir=output_dir,
        select_names=select_names,
        file_label=file_label,
        max_files=max_files,
        skip_existing=skip_existing,
    )


def download_price_full_files(
    source: ChainSource,
    *,
    max_files: int | None = DEFAULT_MAX_FILES,
    skip_existing: bool = SKIP_EXISTING_DOWNLOADS,
) -> list[Path]:
    """Download PriceFull `.gz` files into the source's PriceFull folder."""
    return _download(
        source, source.price_full_dir, select_latest_daily_snapshot_names,
        PRICE_FULL_FILE_LABEL, max_files, skip_existing,
    )


def download_store_files(
    source: ChainSource,
    *,
    max_files: int | None = DEFAULT_MAX_FILES,
    skip_existing: bool = SKIP_EXISTING_DOWNLOADS,
) -> list[Path]:
    """Download Stores files into the source's Stores folder."""
    return _download(
        source, source.stores_dir, select_latest_daily_store_snapshot_names,
        STORES_FILE_LABEL, max_files, skip_existing,
    )


def download_promo_full_files(
    source: ChainSource,
    *,
    max_files: int | None = DEFAULT_MAX_FILES,
    skip_existing: bool = SKIP_EXISTING_DOWNLOADS,
) -> list[Path]:
    """Download PromoFull `.gz` files into the source's PromoFull folder."""
    return _download(
        source, source.promo_full_dir, select_latest_daily_promo_full_snapshot_names,
        PROMO_FULL_FILE_LABEL, max_files, skip_existing,
    )
