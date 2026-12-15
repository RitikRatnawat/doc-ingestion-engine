"""Module to fetch the Webpages HTML content"""

from __future__ import annotations

import asyncio
from urllib.parse import urljoin

import httpx

from .logger import logger
from .security import URLValidator

USER_AGENT = "docingest/0.1 (+https://github.com/RitikRatnawat/doc-ingestion-engine)"
MAX_BYTES = 5_000_000
MAX_REDIRECTS = 5


class FetchError(RuntimeError):
    pass


class PageFetcher:
    def __init__(self) -> None:
        """Constructor for Page Fetcher Class"""

        self.client = httpx.AsyncClient()

    async def _fetch_once(self, url: str) -> tuple[str, str]:
        """Utility Async Method to the Fetch Page content using the URL

        Args:
            url (str): Page URL to be fetched

        Returns:
            tuple(str, str): Tuple of Final URL and HTML Content
        """

        for _ in range(MAX_REDIRECTS):
            URLValidator.is_valid_url(url)

            logger.info(f"Fetching the Page content for the URL ({url})")
            async with self.client.stream(
                "GET", url, follow_redirects=False, headers={"User-Agent": USER_AGENT}
            ) as response:
                if response.is_redirect:
                    logger.debug(f"URL (({url})) is redirected to the Location {response.headers['location']}")
                    url = urljoin(url, response.headers["location"])
                    continue

                if response.status_code >= 500:
                    logger.error(f"Internal Server Error for URL: ({url}) with status code {response.status_code}")
                    raise FetchError(f"Internal Server Error for URL: ({url}) with status code {response.status_code}")

                response.raise_for_status()

                if "html" not in response.headers.get("content-type", ""):
                    logger.error(f"No HTML content is fetched from the URL ({url})")
                    raise FetchError(f"No HTML content is fetched from the URL ({url})")

                logger.info(f"Successfully fetched the Page content from the URL ({url})")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)

                    if len(body) > MAX_BYTES:
                        logger.error(f"Response is too large for URL ({url})")
                        raise FetchError(f"Response is too large for URL ({url})")

                return url, bytes(body).decode(response.encoding or "utf-8", errors="replace")

        logger.error(f"Too Many redirects for the ({url})")
        raise FetchError(f"Too Many redirects for the ({url})")

    async def fetch_html(self, url: str, retries: int = 3) -> tuple[str, str]:
        """Method to fetch HTML content of the Page with retries and redirects

        Args:
            url (str): Page URL to be fetched
            retries (int): Number of times to retry the Page Fetching
        """

        delay = 1.0
        last_exception: Exception | None = None

        for _ in range(retries):
            try:
                return await self._fetch_once(url)

            except (httpx.TransportError, FetchError) as e:
                last_exception = e
                logger.error(f"Error while fetching Page Content for URL ({url}), retrying.....")
                await asyncio.sleep(delay)
                delay *= 2

        logger.error(
            f"Error while fetching Page Content for URL ({url}), retries: {retries} times"
            f" and last Exception raises {last_exception}"
        )
        raise FetchError(
            f"Error while fetching Page Content for URL ({url}), retries: {retries} times"
            f" and last Exception raises {last_exception}"
        )
