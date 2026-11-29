"""Client for a chain's Bina Projects site (Super Bareket: superbareket.binaprojects.com).

The listing, `MainIO_Hok.aspx`, answers JSON (one object per file, `FileNm`)
but returns at most 1,000 rows and mixes in months-old files, so it is asked
per file type and per date (yesterday, today and tomorrow in UTC, which
always covers the Israeli date). A download is two steps: `Download.aspx`
answers the file's real address (`[{"SPath": ...}]`), then that is fetched.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import requests

from src.data_extraction.data_extraction_config import (
    BINA_ALL_NETWORKS,
    BINA_CHAIN_PARAM,
    BINA_DATE_FORMAT,
    BINA_DATE_PARAM,
    BINA_DOWNLOAD_NAME_PARAM,
    BINA_DOWNLOAD_PAGE,
    BINA_DOWNLOAD_PATH_KEY,
    BINA_DOWNLOAD_TIMEOUT_SECONDS,
    BINA_FILE_NAME_KEY,
    BINA_FILE_TYPE_PARAM,
    BINA_LISTING_DAY_OFFSETS,
    BINA_LISTING_PAGE,
    BINA_NETWORK_PARAM,
    BINA_STORE_PARAM,
    BINA_TIMEOUT_SECONDS,
    DOWNLOAD_CHUNK_SIZE_BYTES,
)

NO_DOWNLOAD_PATH_MESSAGE = "The Bina site {url} gave no download address for {name}."


class BinaError(RuntimeError):
    """The Bina site answered, but not with what the downloader expects."""


def _utc_today() -> date:
    return datetime.now(UTC).date()


class BinaSite:
    """One chain's files of one type on its Bina Projects site.

    Args:
        base_url: The chain's Bina site, ending with "/".
        chain_id: The chain's id (the listing's `_` parameter).
        file_type: Bina's file type id (1 Stores, 4 PriceFull, 5 PromoFull).
        session: The HTTP session to use. A new one if omitted (tests pass a fake).
        today: Returns the reference date (tests pin it).
    """

    def __init__(
        self,
        base_url: str,
        chain_id: str,
        file_type: int,
        session: requests.Session | None = None,
        *,
        today: Callable[[], date] = _utc_today,
        timeout: float = BINA_TIMEOUT_SECONDS,
        download_timeout: float = BINA_DOWNLOAD_TIMEOUT_SECONDS,
    ) -> None:
        self._base_url = base_url
        self._chain_id = chain_id
        self._file_type = file_type
        self._session = session or requests.Session()
        self._today = today
        self._timeout = timeout
        self._download_timeout = download_timeout

    def list_names(self) -> list[str]:
        """File names of this type published around today, without duplicates."""
        names: dict[str, None] = {}
        for offset in BINA_LISTING_DAY_OFFSETS:
            day = self._today() + timedelta(days=offset)
            response = self._session.get(
                self._base_url + BINA_LISTING_PAGE,
                params={
                    BINA_CHAIN_PARAM: self._chain_id,
                    BINA_NETWORK_PARAM: BINA_ALL_NETWORKS,
                    BINA_FILE_TYPE_PARAM: self._file_type,
                    BINA_DATE_PARAM: day.strftime(BINA_DATE_FORMAT),
                    BINA_STORE_PARAM: "",
                },
                timeout=self._timeout,
            )
            response.raise_for_status()
            for row in response.json():
                if BINA_FILE_NAME_KEY in row:
                    names[row[BINA_FILE_NAME_KEY]] = None
        return list(names)

    def download(self, name: str, output_path: Path) -> None:
        """Resolve the file's address, then stream it. A failed download leaves no file."""
        response = self._session.get(
            self._base_url + BINA_DOWNLOAD_PAGE,
            params={BINA_DOWNLOAD_NAME_PARAM: name},
            timeout=self._timeout,
        )
        response.raise_for_status()
        rows = response.json()
        if not rows or BINA_DOWNLOAD_PATH_KEY not in rows[0]:
            raise BinaError(NO_DOWNLOAD_PATH_MESSAGE.format(url=self._base_url, name=name))
        try:
            with self._session.get(
                rows[0][BINA_DOWNLOAD_PATH_KEY], stream=True, timeout=self._download_timeout
            ) as file_response:
                file_response.raise_for_status()
                with output_path.open("wb") as file:
                    for chunk in file_response.iter_content(DOWNLOAD_CHUNK_SIZE_BYTES):
                        file.write(chunk)
        except BaseException:
            output_path.unlink(missing_ok=True)
            raise

    def close(self) -> None:
        self._session.close()
