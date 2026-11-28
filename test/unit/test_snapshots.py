from __future__ import annotations

import pytest

from src.data_extraction.snapshots import (
    DailySnapshot,
    is_unsupported_rami_levy_promo_filename,
    parse_price_full_filename,
    parse_promo_full_filename,
    parse_stores_filename,
    select_latest_daily_snapshots,
    snapshot_date_iso,
)


def test_parse_price_full_filename_returns_store_date_and_time() -> None:
    parsed = parse_price_full_filename(
        "PriceFull7290027600007-001-001-20260722-030000.gz"
    )

    assert parsed == ("001", "20260722", "030000")


def test_parse_price_full_filename_rejects_non_price_full_names() -> None:
    assert (
        parse_price_full_filename("PromoFull7290027600007-001-001-20260722-030000.gz")
        is None
    )
    assert (
        parse_price_full_filename("PriceFull7290027600007-001-001-20260722.xml") is None
    )


def test_parse_stores_filename_accepts_four_part_chain_file() -> None:
    parsed = parse_stores_filename("Stores7290027600007-000-20260816-020.gz")

    assert parsed == ("000", "20260816", "020")


def test_parse_stores_filename_accepts_four_part_xml() -> None:
    parsed = parse_stores_filename("Stores7290058140886-000-20260816-050500.xml")

    assert parsed == ("000", "20260816", "050500")


def test_parse_stores_filename_accepts_packed_victory_datetime() -> None:
    parsed = parse_stores_filename("Stores7290696200003-000-20260816060100-060100.gz")

    assert parsed == ("000", "20260816", "060100")


def test_parse_stores_filename_accepts_five_part_name() -> None:
    parsed = parse_stores_filename("Stores7290027600007-000-000-20260722-030000.gz")

    assert parsed == ("000", "20260722", "030000")


def test_select_latest_daily_snapshots_returns_empty_for_no_input() -> None:
    assert select_latest_daily_snapshots([]) == []


def test_select_latest_daily_snapshots_keeps_latest_time_per_store() -> None:
    snapshots = [
        DailySnapshot("001", "20260721", "230000", "previous-day"),
        DailySnapshot("001", "20260722", "010000", "earlier"),
        DailySnapshot("001", "20260722", "030000", "latest"),
        DailySnapshot("002", "20260722", "040000", "store-2"),
    ]

    selected = select_latest_daily_snapshots(snapshots)

    assert [snapshot.payload for snapshot in selected] == ["latest", "store-2"]


def test_parse_promo_full_filename_returns_store_date_and_time() -> None:
    parsed = parse_promo_full_filename(
        "PromoFull7290027600007-001-001-20260816-030000.gz"
    )

    assert parsed == ("001", "20260816", "030000")


def test_parse_promo_full_filename_rejects_non_promo_full_names() -> None:
    assert (
        parse_promo_full_filename("PriceFull7290027600007-001-001-20260816-030000.gz")
        is None
    )


def test_is_unsupported_rami_levy_promo_filename_skips_store_039() -> None:
    assert is_unsupported_rami_levy_promo_filename(
        "PromoFull7290058140886-001-039-20260816-030000.gz"
    )
    assert is_unsupported_rami_levy_promo_filename(
        "PromoFull7290058140886-001-39-20260816-030000.gz"
    )
    assert not is_unsupported_rami_levy_promo_filename(
        "PromoFull7290058140886-001-001-20260816-030000.gz"
    )
    assert not is_unsupported_rami_levy_promo_filename(
        "PromoFull7290027600007-001-039-20260816-030000.gz"
    )


# Real names from the chains' listings on 2026-11-28.
KESHET_SHORT_PRICE_FULL = "PriceFull7290785400000-318-202611280010.gz"
KESHET_LONG_PRICE_FULL = "PriceFull7290785400000-001-014-20261128-001017.gz"
YOCHANANOF_2024_PRICE_FULL = "PriceFull7290803800003-7999-202412271528.gz"
MAHSANEI_HASHUK_STORES = "Stores7290661400001-000-20261128060100-060100.gz"


def test_parse_price_full_filename_reads_the_short_shape() -> None:
    assert parse_price_full_filename(KESHET_SHORT_PRICE_FULL) == ("318", "20261128", "001000")


def test_parse_price_full_filename_reads_the_long_shape_next_to_short_ones() -> None:
    assert parse_price_full_filename(KESHET_LONG_PRICE_FULL) == ("014", "20261128", "001017")


def test_parse_price_full_filename_reads_old_short_names_with_their_own_date() -> None:
    assert parse_price_full_filename(YOCHANANOF_2024_PRICE_FULL) == ("7999", "20241227", "152800")


def test_parse_promo_full_filename_reads_the_short_shape() -> None:
    assert parse_promo_full_filename("PromoFull7290785400000-120-202611280011.gz") == (
        "120",
        "20261128",
        "001100",
    )


def test_parse_stores_filename_reads_mahsanei_hashuk_packed_datetime() -> None:
    assert parse_stores_filename(MAHSANEI_HASHUK_STORES) == ("000", "20261128", "060100")


def test_parse_snapshot_filename_rejects_a_stamp_that_is_not_a_date() -> None:
    assert parse_price_full_filename("PriceFull7290785400000-318-2026112800.gz") is None
    assert parse_price_full_filename("PriceFull7290785400000-318-20261128001X.gz") is None


def test_snapshot_date_iso_reads_both_shapes() -> None:
    assert snapshot_date_iso(KESHET_SHORT_PRICE_FULL, parse_price_full_filename) == "2026-11-28"
    assert snapshot_date_iso(KESHET_LONG_PRICE_FULL, parse_price_full_filename) == "2026-11-28"


def test_snapshot_date_iso_rejects_unknown_names_and_bad_dates() -> None:
    with pytest.raises(ValueError, match="Unexpected filename format"):
        snapshot_date_iso("PriceFull.gz", parse_price_full_filename)
    with pytest.raises(ValueError, match="Invalid date"):
        snapshot_date_iso("PriceFull7290785400000-318-202613280010.gz", parse_price_full_filename)


def test_latest_snapshot_selection_mixes_shapes_by_date_not_by_text() -> None:
    # "202412271528" > "20261128" as text; normalized dates must win instead.
    names = [YOCHANANOF_2024_PRICE_FULL, "PriceFull7290803800003-000-001-20261128-004032.gz"]
    snapshots = [
        DailySnapshot(*parse_price_full_filename(name), payload=name)  # type: ignore[misc]
        for name in names
    ]

    selected = select_latest_daily_snapshots(snapshots)

    assert [snapshot.payload for snapshot in selected] == [names[1]]
