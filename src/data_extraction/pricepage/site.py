"""Client for a shop's paged price page (Hatzi Hinam: shop.hazi-hinam.co.il/Prices).

The page is an HTML table filtered by date (`d`, YYYY-MM-DD) and file type
(`t`: 1 prices, 2 promotions, 3 stores) and split into pages (`p`). Each row
links straight to the file (on Azure storage), and the file name is the
link's last segment. The listing is asked for yesterday, today and tomorrow
in UTC, which always covers the Israeli date.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import requests
from lxml import html as lxml_html

from src.data_extraction.data_extraction_config import (
    DOWNLOAD_CHUNK_SIZE_BYTES,
    PRICE_PAGE_DATE_FORMAT,
    PRICE_PAGE_DATE_PARAM,
    PRICE_PAGE_DOWNLOAD_TIMEOUT_SECONDS,
    PRICE_PAGE_FILTER_NONE,
    PRICE_PAGE_FILTER_PARAM,
    PRICE_PAGE_LAST_PAGE_XPATH,
    PRICE_PAGE_LINK_XPATH,
    PRICE_PAGE_LISTING_DAY_OFFSETS,
    PRICE_PAGE_MAX_PAGES,
    PRICE_PAGE_NUMBER_PATTERN,
    PRICE_PAGE_PAGE_PARAM,
    PRICE_PAGE_TIMEOUT_SECONDS,
    PRICE_PAGE_TYPE_PARAM,
)

PAGE_NUMBER = re.compile(PRICE_PAGE_NUMBER_PATTERN)
UNKNOWN_FILE_MESSAGE = "{name} was not in the price page's listing; list the files first."


def _utc_today() -> date:
    return datetime.now(UTC).date()


def parse_page(html: str) -> tuple[list[str], int]:
    """Return (file links, number of pages) from one listing page (none if it is blank)."""
    if not html.strip():
        return [], 1
    document = lxml_html.fromstring(html)
    links = [str(link) for link in document.xpath(PRICE_PAGE_LINK_XPATH)]
    last = document.xpath(PRICE_PAGE_LAST_PAGE_XPATH)
    match = PAGE_NUMBER.search(str(last[0])) if last else None
    return links, int(match.group(1)) if match else 1


class PricePageSite:
    """One file type's links on a shop's price page.

    Args:
        url: The price page.
        file_type: The page's type filter (1 prices, 2 promotions, 3 stores).
        session: The HTTP session to use. A new one if omitted (tests pass a fake).
        today: Returns the reference date (tests pin it).
    """

    def __init__(
        self,
        url: str,
        file_type: int,
        session: requests.Session | None = None,
        *,
        today: Callable[[], date] = _utc_today,
        timeout: float = PRICE_PAGE_TIMEOUT_SECONDS,
        download_timeout: float = PRICE_PAGE_DOWNLOAD_TIMEOUT_SECONDS,
    ) -> None:
        self._url = url
        self._file_type = file_type
        self._session = session or requests.Session()
        self._today = today
        self._timeout = timeout
        self._download_timeout = download_timeout
        self._links: dict[str, str] = {}

    def list_names(self) -> list[str]:
        """File names of this type published around today; remembers their links."""
        for offset in PRICE_PAGE_LISTING_DAY_OFFSETS:
            day = (self._today() + timedelta(days=offset)).strftime(PRICE_PAGE_DATE_FORMAT)
            page, pages = 1, 1
            while page <= min(pages, PRICE_PAGE_MAX_PAGES):
                response = self._session.get(
                    self._url,
                    params={
                        PRICE_PAGE_DATE_PARAM: day,
                        PRICE_PAGE_TYPE_PARAM: self._file_type,
                        PRICE_PAGE_FILTER_PARAM: PRICE_PAGE_FILTER_NONE,
                        PRICE_PAGE_PAGE_PARAM: page,
                    },
                    timeout=self._timeout,
                )
                response.raise_for_status()
                links, pages = parse_page(response.text)
                for link in links:
                    self._links[link.rsplit("/", 1)[-1]] = link
                page += 1
        return list(self._links)

    def download(self, name: str, output_path: Path) -> None:
        """Stream a listed file to `output_path`. A failed download leaves no file."""
        if name not in self._links:
            raise KeyError(UNKNOWN_FILE_MESSAGE.format(name=name))
        try:
            with self._session.get(
                self._links[name], stream=True, timeout=self._download_timeout
            ) as response:
                response.raise_for_status()
                with output_path.open("wb") as file:
                    for chunk in response.iter_content(DOWNLOAD_CHUNK_SIZE_BYTES):
                        file.write(chunk)
        except BaseException:
            output_path.unlink(missing_ok=True)
            raise

    def close(self) -> None:
        self._session.close()
