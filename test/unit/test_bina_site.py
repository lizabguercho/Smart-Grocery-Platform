"""Super Bareket's Bina Projects site: listing per type and date, two-step download."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.data_extraction.bina.extractor import SuperBareketExtractor
from src.data_extraction.bina.site import BinaError, BinaSite
from src.data_extraction.chain_sources import SUPER_BAREKET_SOURCE
from src.etl.enums import ExtractType
from src.etl.options import PipelineOptions

BASE = "https://superbareket.binaprojects.com/"
CHAIN_ID = "7290875100001"
TODAY = date(2026, 11, 29)
# Real names (2026-11-29). Bina lists ".GZ" in capitals and mixes in old files.
OLD = "PriceFull7290875100001-001-002-20260920-055928.GZ"
STORE_002 = "PriceFull7290875100001-001-002-20261129-040649.GZ"
STORE_068 = "PriceFull7290875100001-002-068-20261129-040649.GZ"
STORE_068_EARLIER = "PriceFull7290875100001-002-068-20261128-040512.GZ"


def response(json_body=None, content: bytes = b"") -> MagicMock:
    result = MagicMock()
    result.json.return_value = json_body
    result.iter_content.return_value = [content]
    result.__enter__.return_value = result
    result.__exit__.return_value = False
    return result


def rows(*names: str) -> list[dict]:
    return [{"FileNm": name, "DateFile": "04:07 29/11/2026", "Store": "2 יהוד"} for name in names]


def test_listing_asks_each_day_for_one_file_type_and_drops_duplicates() -> None:
    session = MagicMock()
    session.get.side_effect = [
        response(rows(STORE_068_EARLIER, STORE_002, STORE_068)),  # yesterday (also lists today)
        response(rows(STORE_002, STORE_068)),
        response([]),
    ]
    site = BinaSite(BASE, CHAIN_ID, 4, session, today=lambda: TODAY)

    names = site.list_names()

    assert names == [STORE_068_EARLIER, STORE_002, STORE_068]
    dates = [call.kwargs["params"]["WDate"] for call in session.get.call_args_list]
    assert dates == ["28/11/2026", "29/11/2026", "30/11/2026"]
    params = session.get.call_args_list[0].kwargs["params"]
    assert (params["_"], params["WFileType"], params["wReshet"]) == (CHAIN_ID, 4, "הכל")
    assert session.get.call_args_list[0].args == (f"{BASE}MainIO_Hok.aspx",)


def test_download_resolves_the_file_address_first(tmp_path: Path) -> None:
    session = MagicMock()
    real = f"{BASE}Download/{STORE_002}"
    session.get.side_effect = [response([{"SPath": real}]), response(content=b"gz")]
    site = BinaSite(BASE, CHAIN_ID, 4, session)

    site.download(STORE_002, tmp_path / STORE_002)

    first, second = session.get.call_args_list
    assert first.args == (f"{BASE}Download.aspx",)
    assert first.kwargs["params"] == {"FileNm": STORE_002}
    assert second.args == (real,)
    assert (tmp_path / STORE_002).read_bytes() == b"gz"


def test_download_without_an_address_raises(tmp_path: Path) -> None:
    session = MagicMock()
    session.get.side_effect = [response([])]

    with pytest.raises(BinaError, match="no download address"):
        BinaSite(BASE, CHAIN_ID, 4, session).download(STORE_002, tmp_path / STORE_002)
    assert not (tmp_path / STORE_002).exists()


def test_super_bareket_keeps_the_latest_file_per_store(tmp_path: Path) -> None:
    source = replace(SUPER_BAREKET_SOURCE, price_full_dir=tmp_path)
    extractor = SuperBareketExtractor(
        ExtractType.PRICES_FULL, PipelineOptions(download=True, max_files=5), source=source
    )
    listing = MagicMock()
    listing.list_names.return_value = [OLD, STORE_068_EARLIER, STORE_002, STORE_068]
    listing.download.side_effect = lambda _name, path: path.write_bytes(b"gz")
    extractor.connect = lambda extract_type: listing  # type: ignore[method-assign]

    files = extractor.extract()

    assert files == [tmp_path / STORE_002, tmp_path / STORE_068]
    listing.close.assert_called_once()


@pytest.mark.parametrize(
    ("extract_type", "file_type"),
    [(ExtractType.PRICES_FULL, 4), (ExtractType.STORES, 1), (ExtractType.PROMO_FULL, 5)],
)
def test_each_extract_type_lists_its_bina_file_type(extract_type, file_type) -> None:
    extractor = SuperBareketExtractor(extract_type, PipelineOptions())

    site = extractor.connect(extract_type)

    assert site._file_type == file_type
    assert site._base_url == BASE
