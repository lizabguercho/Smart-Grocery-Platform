"""Client for a "PublishPrice" price site (Carrefour: prices.carrefour.co.il).

The page has no API: it writes today's folder and its file list into a
script, `const path = '20261129';` and `const files = [{"name": ...}, ...];`.
A file is downloaded from `<site>/<path>/<name>`. Older folders cannot be
listed (the page ignores `?p=./<date>`), so only today's files are available.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import requests

from src.data_extraction.data_extraction_config import (
    DOWNLOAD_CHUNK_SIZE_BYTES,
    PUBLISHPRICE_DOWNLOAD_TIMEOUT_SECONDS,
    PUBLISHPRICE_FILE_NAME_KEY,
    PUBLISHPRICE_FILES_PATTERN,
    PUBLISHPRICE_PATH_PATTERN,
    PUBLISHPRICE_TIMEOUT_SECONDS,
)

PATH_PATTERN = re.compile(PUBLISHPRICE_PATH_PATTERN)
FILES_PATTERN = re.compile(PUBLISHPRICE_FILES_PATTERN)
PAGE_CHANGED_MESSAGE = (
    "The price page {url} no longer lists its files the expected way "
    "(no `const path` / `const files` in its script); the page layout changed."
)


class PublishPriceError(RuntimeError):
    """The price page answered, but not with what the downloader expects."""


def parse_listing(html: str, url: str) -> tuple[str, list[str]]:
    """Return (folder, file names) from the price page's HTML.

    Raises:
        PublishPriceError: If the page has no folder or file list.
    """
    path_match = PATH_PATTERN.search(html)
    files_match = FILES_PATTERN.search(html)
    if path_match is None or files_match is None:
        raise PublishPriceError(PAGE_CHANGED_MESSAGE.format(url=url))
    try:
        entries = json.loads(files_match.group(1))
    except json.JSONDecodeError as error:
        raise PublishPriceError(PAGE_CHANGED_MESSAGE.format(url=url)) from error
    names = [entry[PUBLISHPRICE_FILE_NAME_KEY] for entry in entries if PUBLISHPRICE_FILE_NAME_KEY in entry]
    return path_match.group(1), names


class PublishPriceSite:
    """Today's files on a PublishPrice price site.

    Args:
        base_url: The site, ending with "/".
        session: The HTTP session to use. A new one if omitted (tests pass a fake).
    """

    def __init__(
        self,
        base_url: str,
        session: requests.Session | None = None,
        *,
        timeout: float = PUBLISHPRICE_TIMEOUT_SECONDS,
        download_timeout: float = PUBLISHPRICE_DOWNLOAD_TIMEOUT_SECONDS,
    ) -> None:
        self._base_url = base_url
        self._session = session or requests.Session()
        self._timeout = timeout
        self._download_timeout = download_timeout
        self._folder = ""

    def list_names(self) -> list[str]:
        response = self._session.get(self._base_url, timeout=self._timeout)
        response.raise_for_status()
        self._folder, names = parse_listing(response.text, self._base_url)
        return names

    def download(self, name: str, output_path: Path) -> None:
        """Stream one of today's files to `output_path`. A failed download leaves no file."""
        url = f"{self._base_url}{self._folder}/{name}"
        try:
            with self._session.get(url, stream=True, timeout=self._download_timeout) as response:
                response.raise_for_status()
                with output_path.open("wb") as file:
                    for chunk in response.iter_content(DOWNLOAD_CHUNK_SIZE_BYTES):
                        file.write(chunk)
        except BaseException:
            output_path.unlink(missing_ok=True)
            raise

    def close(self) -> None:
        self._session.close()
