"""HTTPS client for the Cerberus "published prices" portal.

Rami Levy, Yochananof, Osher Ad, Tiv Taam and Keshet Teamim publish here; each
chain has its own public account (username, empty password).

The portal serves the same files as its FTP server. Every page carries a CSRF
token in `<meta name="csrftoken" content="...">`; it is sent back with the
login and with each listing request.
"""

from __future__ import annotations

import re
from pathlib import Path

import requests

from src.data_extraction.data_extraction_config import (
    CERBERUS_PORTAL_BASE_URL,
    CERBERUS_PORTAL_DOWNLOAD_CHUNK_BYTES,
    CERBERUS_PORTAL_DOWNLOAD_PATH,
    CERBERUS_PORTAL_FILES_PAGE_PATH,
    CERBERUS_PORTAL_LIST_PAGE_SIZE,
    CERBERUS_PORTAL_LIST_PATH,
    CERBERUS_PORTAL_LOGIN_PAGE_PATH,
    CERBERUS_PORTAL_LOGIN_PATH,
    CERBERUS_PORTAL_PASSWORD,
    CERBERUS_PORTAL_TIMEOUT_SECONDS,
    )

CSRF_TOKEN_PATTERN = re.compile(r'<meta\s+name="csrftoken"\s+content="([^"]+)"')
LISTING_ROWS_KEY = "aaData"
LISTING_NAME_KEY = "name"
ROOT_DIRECTORY = "/"

MISSING_TOKEN_MESSAGE = "The published-prices portal page {url} has no CSRF token."
LOGIN_FAILED_MESSAGE = (
    "Login to the published-prices portal as {username!r} failed "
    "(it stayed on {url})."
)


class PortalError(RuntimeError):
    """The portal answered, but not with what the downloader expects."""


class PublishedPricesPortal:
    """A signed-in session on the published-prices portal.

    Args:
        session: The HTTP session to use. A new one if omitted (tests pass a fake).
        username: The chain's public portal account.
    """

    def __init__(
        self,
        session: requests.Session | None = None,
        *,
        username: str,
        base_url: str = CERBERUS_PORTAL_BASE_URL,
        password: str = CERBERUS_PORTAL_PASSWORD,
        timeout: float = CERBERUS_PORTAL_TIMEOUT_SECONDS,
    ) -> None:
        self._session = session or requests.Session()
        self._base_url = base_url
        self._username = username
        self._password = password
        self._timeout = timeout
        self._token = ""

    def login(self) -> None:
        """Sign in; afterwards the session's cookies authorize every request.

        Raises:
            PortalError: If a page has no CSRF token or the login is refused.
            requests.HTTPError: If the portal answers with an error status.
        """

        self._token = self._page_token(CERBERUS_PORTAL_LOGIN_PAGE_PATH)
        response = self._session.post(
            self._url(CERBERUS_PORTAL_LOGIN_PATH),
            data={
                "username": self._username,
                "password": self._password,
                "csrftoken": self._token,
            },
            timeout=self._timeout,
        )
        response.raise_for_status()
        # A refused login re-renders the login form at the login URL; success redirects to /file.
        if not response.url.rstrip("/").endswith(CERBERUS_PORTAL_FILES_PAGE_PATH):
            raise PortalError(
                LOGIN_FAILED_MESSAGE.format(username=self._username, url=response.url)
            )
        self._token = _token_from(response.text, response.url)

    def list_names(self) -> list[str]:
        """Return the name of every file in the portal's root directory."""

        response = self._session.post(
            self._url(CERBERUS_PORTAL_LIST_PATH),
            data={
                "sEcho": 1,
                "iDisplayStart": 0,
                "iDisplayLength": CERBERUS_PORTAL_LIST_PAGE_SIZE,
                "cd": ROOT_DIRECTORY,
                "csrftoken": self._token,
            },
            timeout=self._timeout,
        )
        response.raise_for_status()
        return [row[LISTING_NAME_KEY] for row in response.json().get(LISTING_ROWS_KEY, [])]

    def download(self, name: str, output_path: Path) -> None:
        """Stream one file to `output_path`. A failed download leaves no partial file."""

        url = self._url(CERBERUS_PORTAL_DOWNLOAD_PATH.format(name=name))
        try:
            with self._session.get(url, stream=True, timeout=self._timeout) as response:
                response.raise_for_status()
                with output_path.open("wb") as file:
                    for chunk in response.iter_content(CERBERUS_PORTAL_DOWNLOAD_CHUNK_BYTES):
                        file.write(chunk)
        except BaseException:
            output_path.unlink(missing_ok=True)
            raise

    def close(self) -> None:
        self._session.close()

    def _page_token(self, path: str) -> str:
        response = self._session.get(self._url(path), timeout=self._timeout)
        response.raise_for_status()
        return _token_from(response.text, response.url)

    def _url(self, path: str) -> str:
        return f"{self._base_url}{path}"


def _token_from(html: str, url: str) -> str:
    match = CSRF_TOKEN_PATTERN.search(html)
    if match is None:
        raise PortalError(MISSING_TOKEN_MESSAGE.format(url=url))
    return match.group(1)
