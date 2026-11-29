"""Hatzi Hinam's price page: paged HTML listing per type and date, direct file links."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.data_extraction.chain_sources import HATZI_HINAM_SOURCE
from src.data_extraction.named_files import select_latest_daily_store_snapshot_names
from src.data_extraction.pricepage.extractor import HatziHinamExtractor
from src.data_extraction.pricepage.site import PricePageSite, parse_page
from src.etl.enums import ExtractType
from src.etl.options import PipelineOptions

URL = "https://shop.hazi-hinam.co.il/Prices"
BLOB = "https://hazihinamprod01.blob.core.windows.net/regulatories/"
TODAY = date(2026, 11, 29)
# Real names (2026-11-29).
PRICE_FULL_103 = "PriceFull7290700100008-000-103-20261129-005604.gz"
PRICE_FULL_219 = "PriceFull7290700100008-000-219-20261129-092509.gz"
PRICE_219 = "Price7290700100008-000-219-20261129-092208.gz"
PRICE_FULL_103_YESTERDAY = "PriceFull7290700100008-000-103-20261128-000712.gz"
STORES_FULL = "StoresFull7290700100008-000-20261129-005710.gz"


def page(names: list[str], last_page: int = 1) -> str:
    rows = "".join(
        f"<tr><td>29-11-2026</td><td>219</td><td>{name}</td><td>מחירים</td><td>28.8</td>"
        f'<td><a href="{BLOB}{name}">הורדה</a></td></tr>'
        for name in names
    )
    pager = "".join(
        f'<li class="pagination-item"><a href="?p={number}&s=&f=null&t=1&d=2026-11-29">{number}</a></li>'
        for number in range(1, last_page + 1)
    )
    return f"<html><body><table><thead><tr><th>x</th></tr></thead><tbody>{rows}</tbody></table><ul>{pager}</ul></body></html>"


def response(text: str = "", content: bytes = b"") -> MagicMock:
    result = MagicMock()
    result.text = text
    result.iter_content.return_value = [content]
    result.__enter__.return_value = result
    result.__exit__.return_value = False
    return result


def test_parse_page_reads_links_and_page_count() -> None:
    links, pages = parse_page(page([PRICE_FULL_219, PRICE_219], last_page=2))

    assert links == [f"{BLOB}{PRICE_FULL_219}", f"{BLOB}{PRICE_219}"]
    assert pages == 2


def test_listing_walks_every_page_of_each_day() -> None:
    session = MagicMock()
    session.get.side_effect = [
        response(page([PRICE_FULL_103_YESTERDAY])),  # yesterday
        response(page([PRICE_FULL_219, PRICE_219], last_page=2)),  # today, page 1
        response(page([PRICE_FULL_103], last_page=2)),  # today, page 2
        response(page([])),  # tomorrow
    ]
    site = PricePageSite(URL, 1, session, today=lambda: TODAY)

    names = site.list_names()

    assert names == [PRICE_FULL_103_YESTERDAY, PRICE_FULL_219, PRICE_219, PRICE_FULL_103]
    params = [call.kwargs["params"] for call in session.get.call_args_list]
    assert [(p["d"], p["p"]) for p in params] == [
        ("2026-11-28", 1), ("2026-11-29", 1), ("2026-11-29", 2), ("2026-11-30", 1),
    ]
    assert {p["t"] for p in params} == {1}


def test_download_uses_the_listed_link(tmp_path: Path) -> None:
    session = MagicMock()
    session.get.side_effect = [response(page([PRICE_FULL_219])), response(), response(), response(content=b"gz")]
    site = PricePageSite(URL, 1, session, today=lambda: TODAY)
    site.list_names()

    site.download(PRICE_FULL_219, tmp_path / PRICE_FULL_219)

    assert session.get.call_args.args == (f"{BLOB}{PRICE_FULL_219}",)
    assert (tmp_path / PRICE_FULL_219).read_bytes() == b"gz"


def test_download_of_an_unlisted_file_raises(tmp_path: Path) -> None:
    with pytest.raises(KeyError, match="not in the price page"):
        PricePageSite(URL, 1, MagicMock()).download(PRICE_FULL_219, tmp_path / PRICE_FULL_219)


def test_stores_full_names_are_selected() -> None:
    assert select_latest_daily_store_snapshot_names([STORES_FULL], HATZI_HINAM_SOURCE) == [STORES_FULL]


def test_hatzi_hinam_keeps_the_latest_price_full_per_store(tmp_path: Path) -> None:
    source = replace(HATZI_HINAM_SOURCE, price_full_dir=tmp_path)
    extractor = HatziHinamExtractor(
        ExtractType.PRICES_FULL, PipelineOptions(download=True, max_files=5), source=source
    )
    listing = MagicMock()
    listing.list_names.return_value = [PRICE_FULL_103_YESTERDAY, PRICE_FULL_219, PRICE_219, PRICE_FULL_103]
    listing.download.side_effect = lambda _name, path: path.write_bytes(b"gz")
    extractor.connect = lambda extract_type: listing  # type: ignore[method-assign]

    assert extractor.extract() == [tmp_path / PRICE_FULL_103, tmp_path / PRICE_FULL_219]


@pytest.mark.parametrize(
    ("extract_type", "file_type"),
    [(ExtractType.PRICES_FULL, 1), (ExtractType.PROMO_FULL, 2), (ExtractType.STORES, 3)],
)
def test_each_extract_type_lists_its_page_type(extract_type, file_type) -> None:
    site = HatziHinamExtractor(extract_type, PipelineOptions()).connect(extract_type)

    assert site._file_type == file_type
    assert site._url == URL
