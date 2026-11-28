"""Tests for the published-prices portal client (fake HTTP session, no network)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from src.data_extraction.cerberus.portal import PortalError, PublishedPricesPortal

BASE = "https://portal.example"
LOGIN_PAGE = '<html><head>\t\t<meta name="csrftoken" content="login-token"/>\r</head></html>'
FILES_PAGE = '<html><head><meta name="csrftoken" content="files-token"/></head></html>'
PRICE = "PriceFull7290058140886-001-001-20261128-030000.gz"


def response(text: str = "", url: str = "", json: dict | None = None, chunks=(), status: int = 200):
    res = MagicMock()
    res.text, res.url, res.status_code = text, url, status
    res.json.return_value = json or {}
    res.iter_content.return_value = list(chunks)
    res.__enter__.return_value = res
    res.raise_for_status.side_effect = (
        requests.HTTPError(f"{status}") if status >= 400 else None
    )
    return res


def signed_in_session() -> MagicMock:
    session = MagicMock()
    session.get.return_value = response(LOGIN_PAGE, f"{BASE}/login")
    session.post.return_value = response(FILES_PAGE, f"{BASE}/file")
    return session


def test_login_sends_the_page_token_and_keeps_the_files_page_token() -> None:
    session = signed_in_session()
    portal = PublishedPricesPortal(session, base_url=BASE, username="RamiLevi", password="")

    portal.login()

    url, = session.post.call_args.args
    assert url == f"{BASE}/login/user"
    assert session.post.call_args.kwargs["data"] == {
        "username": "RamiLevi", "password": "", "csrftoken": "login-token",
    }
    session.post.return_value = response(json={"aaData": []})
    portal.list_names()
    assert session.post.call_args.kwargs["data"]["csrftoken"] == "files-token"


def test_a_refused_login_raises() -> None:
    session = signed_in_session()
    session.post.return_value = response(LOGIN_PAGE, f"{BASE}/login/user")

    with pytest.raises(PortalError, match="failed"):
        PublishedPricesPortal(session, username="RamiLevi", base_url=BASE).login()


def test_a_page_without_token_raises() -> None:
    session = MagicMock()
    session.get.return_value = response("<html></html>", f"{BASE}/login")

    with pytest.raises(PortalError, match="CSRF"):
        PublishedPricesPortal(session, username="RamiLevi", base_url=BASE).login()


def test_list_names_returns_every_file_name() -> None:
    session = signed_in_session()
    portal = PublishedPricesPortal(session, username="RamiLevi", base_url=BASE)
    portal.login()
    session.post.return_value = response(json={"aaData": [{"name": PRICE}, {"name": "Stores.xml"}]})

    assert portal.list_names() == [PRICE, "Stores.xml"]
    assert session.post.call_args.args == (f"{BASE}/file/json/dir",)


def test_download_streams_the_file(tmp_path: Path) -> None:
    session = MagicMock()
    session.get.return_value = response(chunks=[b"ab", b"cd"])
    target = tmp_path / PRICE

    PublishedPricesPortal(session, username="RamiLevi", base_url=BASE).download(PRICE, target)

    assert target.read_bytes() == b"abcd"
    assert session.get.call_args.args == (f"{BASE}/file/d/{PRICE}",)
    assert session.get.call_args.kwargs["stream"] is True


def test_a_failed_download_leaves_no_partial_file(tmp_path: Path) -> None:
    session = MagicMock()
    session.get.return_value = response(status=404)
    target = tmp_path / PRICE

    with pytest.raises(requests.HTTPError):
        PublishedPricesPortal(session, username="RamiLevi", base_url=BASE).download(PRICE, target)

    assert not target.exists()
