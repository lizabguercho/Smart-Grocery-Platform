from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.data_extraction.cerberus.download import (
    download_price_full_files,
    download_store_files,
    select_latest_daily_promo_full_snapshot_names,
    select_latest_daily_snapshot_names,
    select_latest_daily_store_snapshot_names,
)
from src.data_extraction.cerberus.extractor import (
    KeshetTeamimExtractor,
    OsherAdExtractor,
    RamiLevyExtractor,
    TivTaamExtractor,
    YochananofExtractor,
)
from src.data_extraction.chain_sources import (
    KESHET_TEAMIM_SOURCE,
    RAMI_LEVY_SOURCE,
    YOCHANANOF_SOURCE,
)
from src.etl.enums import ExtractType
from src.etl.options import PipelineOptions

DOWNLOAD_MODULE = "src.data_extraction.cerberus.download"
EXTRACTOR_MODULE = "src.data_extraction.cerberus.extractor"
STORES_LATEST = "Stores7290058140886-000-20260816-050500.xml"
STORES_EARLIER = "Stores7290058140886-000-20260816-040500.xml"
PRICE_FULL_NAME = "PriceFull7290058140886-001-001-20260816-030000.gz"
PROMO_001_LATEST = "PromoFull7290058140886-001-001-20260816-030000.gz"
PROMO_001_EARLIER = "PromoFull7290058140886-001-001-20260816-010000.gz"
PROMO_039 = "PromoFull7290058140886-001-039-20260816-040000.gz"
PROMO_039_NEWER_DATE = "PromoFull7290058140886-001-039-20260817-010000.gz"


def fake_portal(names: list[str], payload: bytes) -> MagicMock:
    """A signed-in portal that lists `names` and writes `payload` for any download."""

    portal = MagicMock()
    portal.list_names.return_value = names
    portal.download.side_effect = lambda _name, path: path.write_bytes(payload)
    return portal


def test_select_latest_daily_store_snapshot_names_ignores_price_full() -> None:
    selected = select_latest_daily_store_snapshot_names(
        [PRICE_FULL_NAME, STORES_EARLIER, STORES_LATEST],
        RAMI_LEVY_SOURCE,
    )

    assert selected == [STORES_LATEST]


def test_download_price_full_files_writes_to_rami_levy_price_full_dir(
    tmp_path: Path,
) -> None:
    source = replace(RAMI_LEVY_SOURCE, price_full_dir=tmp_path)
    portal = fake_portal([PRICE_FULL_NAME], b"price-full")

    with patch(f"{DOWNLOAD_MODULE}._connect", return_value=portal):
        files = download_price_full_files(source, max_files=3, skip_existing=False)

    assert files == [tmp_path / PRICE_FULL_NAME]
    assert (tmp_path / PRICE_FULL_NAME).read_bytes() == b"price-full"
    portal.download.assert_called_once()
    portal.close.assert_called_once()


def test_rami_levy_extractor_price_full_uses_local_files(
    tmp_path: Path,
) -> None:
    local_file = tmp_path / PRICE_FULL_NAME
    local_file.write_bytes(b"unused")
    source = replace(RAMI_LEVY_SOURCE, price_full_dir=tmp_path)
    extractor = RamiLevyExtractor(
        ExtractType.PRICES_FULL,
        PipelineOptions(download=False),
        source=source,
    )

    download = MagicMock()
    with patch(f"{EXTRACTOR_MODULE}.download_price_full_files", download):
        files = extractor.extract()

    download.assert_not_called()
    assert files == [local_file]


def test_download_store_files_writes_to_rami_levy_stores_dir(
    tmp_path: Path,
) -> None:
    source = replace(RAMI_LEVY_SOURCE, stores_dir=tmp_path)
    portal = fake_portal([STORES_LATEST], b"stores-xml")

    with patch(f"{DOWNLOAD_MODULE}._connect", return_value=portal):
        files = download_store_files(source, max_files=3, skip_existing=False)

    assert files == [tmp_path / STORES_LATEST]
    assert (tmp_path / STORES_LATEST).read_bytes() == b"stores-xml"
    portal.download.assert_called_once()
    portal.close.assert_called_once()


def test_rami_levy_extractor_stores_downloads() -> None:
    downloaded_files = [Path("data/raw/stores/rami_levy") / STORES_LATEST]
    extractor = RamiLevyExtractor(
        ExtractType.STORES,
        PipelineOptions(download=True, max_files=3),
    )

    with patch(
        f"{EXTRACTOR_MODULE}.download_store_files",
        return_value=downloaded_files,
    ) as download:
        files = extractor.extract()

    download.assert_called_once_with(RAMI_LEVY_SOURCE, max_files=3)
    assert files == downloaded_files


def test_rami_levy_extractor_stores_uses_local_files(
    tmp_path: Path,
) -> None:
    local_file = tmp_path / STORES_LATEST
    local_file.write_bytes(b"unused")
    source = replace(RAMI_LEVY_SOURCE, stores_dir=tmp_path)
    extractor = RamiLevyExtractor(
        ExtractType.STORES,
        PipelineOptions(download=False),
        source=source,
    )

    download = MagicMock()
    with patch(f"{EXTRACTOR_MODULE}.download_store_files", download):
        files = extractor.extract()

    download.assert_not_called()
    assert files == [local_file]


def test_select_latest_daily_promo_full_snapshot_names_skips_store_039() -> None:
    selected = select_latest_daily_promo_full_snapshot_names(
        [
            PRICE_FULL_NAME,
            PROMO_001_EARLIER,
            PROMO_001_LATEST,
            PROMO_039,
            PROMO_039_NEWER_DATE,
        ],
        RAMI_LEVY_SOURCE,
    )

    assert selected == [PROMO_001_LATEST]


def test_rami_levy_extractor_promo_full_downloads() -> None:
    downloaded_files = [Path("data/raw/promo_full/rami_levy") / PROMO_001_LATEST]
    extractor = RamiLevyExtractor(
        ExtractType.PROMO_FULL,
        PipelineOptions(download=True, max_files=3),
    )

    with patch(
        f"{EXTRACTOR_MODULE}.download_promo_full_files",
        return_value=downloaded_files,
    ) as download:
        files = extractor.extract()

    download.assert_called_once_with(RAMI_LEVY_SOURCE, max_files=3)
    assert files == downloaded_files


def test_rami_levy_extractor_promo_full_uses_local_files_and_skips_039(
    tmp_path: Path,
) -> None:
    local_file = tmp_path / PROMO_001_LATEST
    skipped = tmp_path / PROMO_039
    local_file.write_bytes(b"unused")
    skipped.write_bytes(b"unsupported")
    source = replace(RAMI_LEVY_SOURCE, promo_full_dir=tmp_path)
    extractor = RamiLevyExtractor(
        ExtractType.PROMO_FULL,
        PipelineOptions(download=False),
        source=source,
    )

    download = MagicMock()
    with patch(f"{EXTRACTOR_MODULE}.download_promo_full_files", download):
        files = extractor.extract()

    download.assert_not_called()
    assert files == [local_file]


# Real listings (excerpts) from the portal on 2026-11-28.
KESHET_LISTING = [
    "PriceFull7290055700007-0820-202403281445.gz",  # another chain's file, from 2024
    "PriceFull7290785400000-001-014-20261128-001017.gz",
    "PriceFull7290785400000-013-202611280010.gz",
    "PriceFull7290785400000-013-202611280043.gz",
    "PriceFull7290785400000-318-202611280010.gz",
    "Price7290785400000-318-202611281200.gz",
    "PromoFull7290785400000-318-202611280010.gz",
    "Stores7290785400000-000-20261127-051000.xml",
    "Stores7290785400000-000-20261128-051000.xml",
]
YOCHANANOF_LISTING = [
    "PriceFull7290803800003-7999-202412271528.gz",
    "PriceFull7290803800003-000-001-20261128-004032.gz",
    "PriceFull7290803800003-000-004-20261128-004032.gz",
    "PromoFull0000000000000-00-1-202506230505.gz",
    "PromoFull7290803800003-000-039-20261128-004032.gz",
]


def test_keshet_selection_reads_short_names_and_ignores_other_chains() -> None:
    selected = select_latest_daily_snapshot_names(KESHET_LISTING, KESHET_TEAMIM_SOURCE)

    assert selected == [
        "PriceFull7290785400000-013-202611280043.gz",
        "PriceFull7290785400000-001-014-20261128-001017.gz",
        "PriceFull7290785400000-318-202611280010.gz",
    ]


def test_keshet_store_and_promo_selection() -> None:
    assert select_latest_daily_store_snapshot_names(KESHET_LISTING, KESHET_TEAMIM_SOURCE) == [
        "Stores7290785400000-000-20261128-051000.xml"
    ]
    assert select_latest_daily_promo_full_snapshot_names(
        KESHET_LISTING, KESHET_TEAMIM_SOURCE
    ) == ["PromoFull7290785400000-318-202611280010.gz"]


def test_yochananof_selection_skips_the_2024_files() -> None:
    selected = select_latest_daily_snapshot_names(YOCHANANOF_LISTING, YOCHANANOF_SOURCE)

    assert selected == [
        "PriceFull7290803800003-000-001-20261128-004032.gz",
        "PriceFull7290803800003-000-004-20261128-004032.gz",
    ]


def test_store_039_promos_are_kept_for_chains_other_than_rami_levy() -> None:
    selected = select_latest_daily_promo_full_snapshot_names(
        YOCHANANOF_LISTING, YOCHANANOF_SOURCE
    )

    assert selected == ["PromoFull7290803800003-000-039-20261128-004032.gz"]


@pytest.mark.parametrize(
    ("extractor_cls", "username"),
    [
        (RamiLevyExtractor, "RamiLevi"),
        (YochananofExtractor, "yohananof"),
        (OsherAdExtractor, "osherad"),
        (TivTaamExtractor, "TivTaam"),
        (KeshetTeamimExtractor, "Keshet"),
    ],
)
def test_each_cerberus_chain_signs_in_with_its_own_account(
    extractor_cls: type, username: str, tmp_path: Path
) -> None:
    source = replace(extractor_cls.source, price_full_dir=tmp_path)
    extractor = extractor_cls(
        ExtractType.PRICES_FULL, PipelineOptions(download=True, max_files=1), source=source
    )
    portal = fake_portal([], b"")

    with patch(f"{DOWNLOAD_MODULE}.PublishedPricesPortal", return_value=portal) as portal_cls:
        assert extractor.extract() == []

    portal_cls.assert_called_once_with(username=username)
    portal.login.assert_called_once()
