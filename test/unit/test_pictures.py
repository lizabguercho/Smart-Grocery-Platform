"""Tests for fetching product pictures (no network)."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from src.agent_platform.grocery import pictures

URL = "https://images.openfoodfacts.org/images/products/729/001/979/0259/front_he.6.200.jpg"
BACKUP = "https://openfoodfacts-images.s3.eu-west-3.amazonaws.com/data/729/001/979/0259/7.400.jpg"
LOOKUP = "https://world.openfoodfacts.org/api/v2/product/7290019790259?fields=images"
JPEG = pictures.JPEG_START + b"photo"
FRONT_IS_7 = httpx.Response(200, json={"product": {"images": {"front_he": {"imgid": "7"}}}})


def store(answers: dict[str, httpx.Response], asked: list[str]) -> pictures.PictureStore:
    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return answers.get(str(request.url), httpx.Response(404))

    return pictures.PictureStore(httpx.MockTransport(answer))


def get(answers: dict[str, httpx.Response], url: str = URL, times: int = 1) -> tuple[list[bytes | None], list[str]]:
    asked: list[str] = []

    async def run() -> list[bytes | None]:
        shelf = store(answers, asked)
        return [await shelf.get(url) for _ in range(times)]

    return asyncio.run(run()), asked


def test_a_picture_is_fetched_once() -> None:
    assert get({URL: httpx.Response(200, content=JPEG)}, times=2) == ([JPEG, JPEG], [URL])


@pytest.mark.parametrize("broken", [httpx.Response(200, content=b""), httpx.Response(503), httpx.Response(200, text="<html>")])
def test_the_public_backup_is_used_when_the_picture_server_fails(broken: httpx.Response) -> None:
    found, asked = get({URL: broken, LOOKUP: FRONT_IS_7, BACKUP: httpx.Response(200, content=JPEG)})
    assert (found, asked) == ([JPEG], [URL, LOOKUP, BACKUP])


def test_a_failure_is_not_asked_again_right_away() -> None:
    found, asked = get({}, times=3)
    assert found == [None, None, None]
    assert asked == [URL, LOOKUP]


@pytest.mark.parametrize(
    "url", ["http://localhost/a.jpg", "https://example.com/images/products/1/front_he.6.200.jpg", URL + "?x=1", ""]
)
def test_only_the_sources_own_pictures_are_fetched(url: str) -> None:
    assert get({}, url) == ([None], [])


def test_people_asking_together_share_one_request() -> None:
    asked: list[str] = []

    async def run() -> list[bytes | None]:
        shelf = store({URL: httpx.Response(200, content=JPEG)}, asked)
        return await asyncio.gather(*(shelf.get(URL) for _ in range(5)))

    assert asyncio.run(run()) == [JPEG] * 5
    assert asked == [URL]
