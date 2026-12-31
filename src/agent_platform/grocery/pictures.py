"""Product pictures from Open Food Facts, fetched by this server and kept in memory.

The browser asks this app for a picture, never Open Food Facts: people's searches stay
here, and a picture that was fetched once still shows when their server is down.
When their picture server fails, the same photo is taken from their public backup
(https://registry.opendata.aws/openfoodfacts-images/), which needs one lookup to learn
which of the product's photos is the front.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import OrderedDict

import httpx

from src.data_extraction.data_extraction_config import OPEN_FOOD_FACTS_USER_AGENT

LOGGER = logging.getLogger(__name__)

# https://images.openfoodfacts.org/images/products/729/001/979/0259/front_he.6.200.jpg
PICTURE_URL = re.compile(
    r"https://images\.open(food|beauty)facts\.org/images/products/([\d/]+)/(front(?:_[a-z]{2,3})?)\.\d+\.\d+\.jpg"
)
LOOKUP_URL = "https://world.openfoodfacts.org/api/v2/product/{code}?fields=images"
BACKUP_URL = "https://openfoodfacts-images.s3.eu-west-3.amazonaws.com/data/{path}/{photo}.400.jpg"
JPEG_START = b"\xff\xd8\xff"
MAX_PICTURE_BYTES = 1_000_000
TIMEOUT_SECONDS = 8
MAX_PICTURES = 3000  # about 40 MB
MAX_REQUESTS_AT_ONCE = 6
RETRY_AFTER_SECONDS = 600


async def fetch_picture(client: httpx.AsyncClient, url: str) -> bytes | None:
    """The picture at `url`, or the same photo from the public backup; None when neither works."""

    match = PICTURE_URL.fullmatch(url)
    if match is None:
        return None
    picture = await _get_jpeg(client, url)
    source, path, front = match.groups()
    if picture is not None or source != "food":
        return picture
    try:
        answer = await client.get(LOOKUP_URL.format(code=path.replace("/", "")))
        photo = int(answer.raise_for_status().json()["product"]["images"][front]["imgid"])
    except (httpx.HTTPError, httpx.InvalidURL, KeyError, TypeError, ValueError):
        return None
    return await _get_jpeg(client, BACKUP_URL.format(path=path, photo=photo))


async def _get_jpeg(client: httpx.AsyncClient, url: str) -> bytes | None:
    try:
        answer = await client.get(url)
    except httpx.HTTPError:
        return None
    body = answer.content
    is_picture = answer.status_code == httpx.codes.OK and body.startswith(JPEG_START)
    return body if is_picture and len(body) <= MAX_PICTURE_BYTES else None


class PictureStore:
    """Pictures already fetched, the least recently used dropped first; failures are retried later."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._pictures: OrderedDict[str, bytes] = OrderedDict()
        self._failed_at: dict[str, float] = {}
        self._running: dict[str, asyncio.Task[bytes | None]] = {}
        self._slots = asyncio.Semaphore(MAX_REQUESTS_AT_ONCE)

    async def get(self, url: str) -> bytes | None:
        if url in self._pictures:
            self._pictures.move_to_end(url)
            return self._pictures[url]
        if time.monotonic() - self._failed_at.get(url, -RETRY_AFTER_SECONDS) < RETRY_AFTER_SECONDS:
            return None
        task = self._running.get(url)
        if task is None:
            task = self._running[url] = asyncio.create_task(self._fetch(url))
            task.add_done_callback(lambda _: self._running.pop(url, None))
        return await asyncio.shield(task)

    async def _fetch(self, url: str) -> bytes | None:
        headers = {"User-Agent": OPEN_FOOD_FACTS_USER_AGENT}
        async with self._slots, httpx.AsyncClient(
            headers=headers, timeout=TIMEOUT_SECONDS, transport=self._transport
        ) as client:
            picture = await fetch_picture(client, url)
        if picture is None:
            LOGGER.info("No picture could be fetched from %s", url)
            self._failed_at[url] = time.monotonic()
            return None
        self._failed_at.pop(url, None)
        self._pictures[url] = picture
        while len(self._pictures) > MAX_PICTURES:
            self._pictures.popitem(last=False)
        return picture
