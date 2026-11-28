from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Generic, TypeVar

from src.data_extraction.data_extraction_config import (
    GZIP_EXTENSION,
    PRICE_FULL_FILENAME_MIN_PARTS,
    PRICE_FULL_FILENAME_PREFIX,
    PROMO_FULL_FILENAME_MIN_PARTS,
    PROMO_FULL_FILENAME_PREFIX,
    RAMI_LEVY_CHAIN_ID,
    RAMI_LEVY_UNSUPPORTED_STORE_ID,
    SHORT_SNAPSHOT_FILENAME_MIN_PARTS,
    SHORT_SNAPSHOT_MISSING_SECONDS,
    SHORT_SNAPSHOT_STAMP_DIGITS,
    SNAPSHOT_DATE_DIGITS,
    STORES_FILENAME_MIN_PARTS,
    STORES_FILENAME_PREFIX,
    XML_EXTENSION,
)
from src.etl.constants import SNAPSHOT_SELECTION_MESSAGE

T = TypeVar("T")


@dataclass(frozen=True)
class DailySnapshot(Generic[T]):
    store_id: str
    date: str
    time: str
    payload: T


def parse_snapshot_filename(
    name: str,
    prefix: str,
    min_parts: int = PRICE_FULL_FILENAME_MIN_PARTS,
    suffixes: tuple[str, ...] = (GZIP_EXTENSION,),
) -> tuple[str, str, str] | None:
    """Return (store_id, date, time) from a snapshot filename, or None.

    `date` is always YYYYMMDD so names in different shapes compare correctly
    (see the shapes next to `PRICE_FULL_FILENAME_MIN_PARTS`):

    - long ``PriceFull7290027600007-001-001-20260722-030000.gz`` gives
      ``("001", "20260722", "030000")``; Victory's packed
      ``Stores7290696200003-000-20260816060100-060100.gz`` gives
      ``("000", "20260816", "060100")``.
    - short ``PriceFull7290785400000-318-202611280010.gz`` gives
      ``("318", "20261128", "001000")``.
    """
    lowered = name.lower()
    if not lowered.startswith(prefix):
        return None
    suffix = next((item for item in suffixes if lowered.endswith(item)), None)
    if suffix is None:
        return None
    parts = name[: -len(suffix)].split("-")

    if len(parts) >= min_parts and _starts_with_date(parts[-2]):
        return parts[-3], parts[-2][:SNAPSHOT_DATE_DIGITS], parts[-1]

    stamp = parts[-1]
    if (
        len(parts) >= SHORT_SNAPSHOT_FILENAME_MIN_PARTS
        and len(stamp) == SHORT_SNAPSHOT_STAMP_DIGITS
        and stamp.isdigit()
    ):
        return (
            parts[-2],
            stamp[:SNAPSHOT_DATE_DIGITS],
            stamp[SNAPSHOT_DATE_DIGITS:] + SHORT_SNAPSHOT_MISSING_SECONDS,
        )
    return None


def _starts_with_date(text: str) -> bool:
    return len(text) >= SNAPSHOT_DATE_DIGITS and text[:SNAPSHOT_DATE_DIGITS].isdigit()


def snapshot_date_iso(name: str, parse_filename: Callable[[str], tuple[str, str, str] | None]) -> str:
    """Return the snapshot date of a file name as ISO ``YYYY-MM-DD``.

    Raises:
        ValueError: If the name is not a snapshot name or its date is invalid.
    """
    parsed = parse_filename(name)
    if parsed is None:
        raise ValueError(f"Unexpected filename format: {name}")
    _, date_text, _ = parsed
    try:
        return date(int(date_text[0:4]), int(date_text[4:6]), int(date_text[6:8])).isoformat()
    except ValueError:
        raise ValueError(f"Invalid date '{date_text}' in filename: {name}") from None


def parse_price_full_filename(name: str) -> tuple[str, str, str] | None:
    return parse_snapshot_filename(name, PRICE_FULL_FILENAME_PREFIX)


def parse_stores_filename(name: str) -> tuple[str, str, str] | None:
    return parse_snapshot_filename(
        name,
        STORES_FILENAME_PREFIX,
        min_parts=STORES_FILENAME_MIN_PARTS,
        suffixes=(GZIP_EXTENSION, XML_EXTENSION),
    )


def parse_promo_full_filename(name: str) -> tuple[str, str, str] | None:
    return parse_snapshot_filename(
        name,
        PROMO_FULL_FILENAME_PREFIX,
        min_parts=PROMO_FULL_FILENAME_MIN_PARTS,
    )


def is_unsupported_rami_levy_store_id(store_id: str | None) -> bool:
    if store_id is None:
        return False
    unsupported = RAMI_LEVY_UNSUPPORTED_STORE_ID.strip().lstrip("0")
    return store_id.strip().lstrip("0") == unsupported


def is_unsupported_rami_levy_promo_filename(name: str) -> bool:
    lowered = name.lower()
    if not lowered.startswith(PROMO_FULL_FILENAME_PREFIX + RAMI_LEVY_CHAIN_ID):
        return False
    parsed = parse_promo_full_filename(name)
    if parsed is None:
        return False
    store_id, _, _ = parsed
    return is_unsupported_rami_levy_store_id(store_id)


def select_latest_daily_snapshots(
    snapshots: list[DailySnapshot[T]],
) -> list[DailySnapshot[T]]:
    """Keep the latest snapshot per store for the latest available date."""
    if not snapshots:
        return []

    latest_date = max(snapshot.date for snapshot in snapshots)
    same_day_snapshots = [
        snapshot for snapshot in snapshots if snapshot.date == latest_date
    ]

    latest_by_store: dict[str, DailySnapshot[T]] = {}
    for snapshot in same_day_snapshots:
        current = latest_by_store.get(snapshot.store_id)
        if current is None or snapshot.time > current.time:
            latest_by_store[snapshot.store_id] = snapshot

    selected = [latest_by_store[store_id] for store_id in sorted(latest_by_store)]
    print(
        SNAPSHOT_SELECTION_MESSAGE.format(
            latest_date=latest_date,
            count=len(selected),
        ),
        flush=True,
    )
    return selected
