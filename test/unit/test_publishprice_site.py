"""Carrefour's price site: listing parsed from the page script, downloads by folder."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from src.data_extraction.chain_sources import CARREFOUR_SOURCE
from src.data_extraction.publishprice.extractor import CarrefourExtractor
from src.data_extraction.publishprice.site import (
    PublishPriceError,
    PublishPriceSite,
    parse_listing,
)
from src.data_extraction.source_extractor import NoFilesPublishedError
from src.etl.enums import ExtractType
from src.etl.options import PipelineOptions

BASE = "https://prices.carrefour.co.il/"
PRICE_FULL_004 = "PriceFull7290055700007-001-004-20261129-051016.gz"
PRICE_FULL_009 = "PriceFull7290055700007-001-009-20261129-051020.gz"
# Shape of the real page (2026-11-29): the folder and file list live in a script.
PAGE = """<html><body><table></table>
<script>
    const path = '20261129';
    const files = [{"name":"Price7290055700007-001-002-20261129-080001.gz","size":7085,"modified":"07:58 29-11-2026"},""" \
    f"""{{"name":"{PRICE_FULL_004}","size":919941,"modified":"05:10 29-11-2026"}},""" \
    f"""{{"name":"{PRICE_FULL_009}","size":1000,"modified":"05:10 29-11-2026"}},""" \
    """{"name":"Stores7290055700007-000-20261129-000100.xml","size":61394,"modified":"00:01 29-11-2026"}];
    renderFiles(files);
</script>
<script>other();</script>
</body></html>"""
EARLY_PAGE = """<script>
    const path = '20261129';
    const files = [{"name":"Stores7290055700007-000-20261129-000100.xml","size":61394,"modified":"00:01 29-11-2026"}];
</script>"""


def response(text: str = "", url: str = BASE, content: bytes = b"") -> MagicMock:
    result = MagicMock()
    result.text, result.url = text, url
    result.iter_content.return_value = [content]
    result.__enter__.return_value = result
    result.__exit__.return_value = False
    return result


def test_parse_listing_reads_the_folder_and_names() -> None:
    folder, names = parse_listing(PAGE, BASE)

    assert folder == "20261129"
    assert names[1:3] == [PRICE_FULL_004, PRICE_FULL_009]
    assert len(names) == 4


def test_parse_listing_says_the_page_changed() -> None:
    with pytest.raises(PublishPriceError, match="layout changed"):
        parse_listing("<html><script>const other = 1;</script></html>", BASE)


def test_download_uses_todays_folder(tmp_path: Path) -> None:
    session = MagicMock()
    session.get.side_effect = [response(PAGE), response(content=b"gz")]
    site = PublishPriceSite(BASE, session)

    site.list_names()
    site.download(PRICE_FULL_004, tmp_path / PRICE_FULL_004)

    assert session.get.call_args.args == (f"{BASE}20261129/{PRICE_FULL_004}",)
    assert (tmp_path / PRICE_FULL_004).read_bytes() == b"gz"


def test_a_failed_download_leaves_no_file(tmp_path: Path) -> None:
    session = MagicMock()
    failing = response()
    failing.raise_for_status.side_effect = requests.HTTPError("404")
    session.get.side_effect = [response(PAGE), failing]
    site = PublishPriceSite(BASE, session)
    site.list_names()

    with pytest.raises(requests.HTTPError):
        site.download(PRICE_FULL_004, tmp_path / PRICE_FULL_004)
    assert not (tmp_path / PRICE_FULL_004).exists()


def _extractor(tmp_path: Path, session: MagicMock) -> CarrefourExtractor:
    source = replace(CARREFOUR_SOURCE, price_full_dir=tmp_path)
    extractor = CarrefourExtractor(
        ExtractType.PRICES_FULL, PipelineOptions(download=True, max_files=5), source=source
    )
    extractor.connect = lambda _extract_type: PublishPriceSite(BASE, session)  # type: ignore[method-assign]
    return extractor


def test_carrefour_downloads_the_latest_price_full_per_store(tmp_path: Path) -> None:
    session = MagicMock()
    session.get.side_effect = [response(PAGE), response(content=b"a"), response(content=b"b")]

    files = _extractor(tmp_path, session).extract()

    assert files == [tmp_path / PRICE_FULL_004, tmp_path / PRICE_FULL_009]


def test_carrefour_fails_visibly_before_it_publishes(tmp_path: Path) -> None:
    session = MagicMock()
    session.get.side_effect = [response(EARLY_PAGE)]

    with pytest.raises(NoFilesPublishedError, match="carrefour.*PriceFull"):
        _extractor(tmp_path, session).extract()
