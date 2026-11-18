"""
Base scraper classes shared by all scrapers in this project.

BaseScraper  — uses httpx.AsyncClient internally; exposes a synchronous _get()
               by driving the async client through a private event loop.
               All UAE directory scrapers and API scrapers inherit from this.
RawLead      — output type for API-backed scrapers (Apollo, Lusha, LinkedIn).
RawCompany   — output type for UAE directory scrapers; maps 1-to-1 with the DB table.
"""
import asyncio
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlparse

import warnings

import httpx
from bs4 import BeautifulSoup

warnings.filterwarnings("ignore")
from fake_useragent import UserAgent
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class RawLead:
    """Output type for Apollo / Lusha / LinkedIn scrapers."""
    company_name: str
    source: str
    source_url: str
    sector: str = ""
    job_title: str = ""
    job_url: str = ""
    location: str = ""
    company_size: str = ""
    description: str = ""
    technologies: list = field(default_factory=list)
    raw_data: dict = field(default_factory=dict)


@dataclass
class RawCompany:
    """
    Output type for UAE directory scrapers.
    Fields map 1-to-1 with the Company DB table columns the pipeline writes.
    """
    name: str
    source: str       # scraper identifier, e.g. "dubai_chamber"
    source_url: str   # page the record came from
    website: str = ""
    city: str = ""
    sector: str = ""  # aquaculture | agriculture | manufacturing | food | real_estate
    employee_range: str = ""
    raw_data: dict = field(default_factory=dict)

    @property
    def domain(self) -> str:
        if not self.website:
            return ""
        url = self.website if "://" in self.website else f"https://{self.website}"
        return urlparse(url).netloc.lstrip("www.").lower()


# ---------------------------------------------------------------------------
# Base scraper
# ---------------------------------------------------------------------------

class BaseScraper(ABC):
    name: str = "base"
    base_url: str = ""

    def __init__(self):
        self._ua = UserAgent()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._client: httpx.AsyncClient | None = None

    # ---- Headers ----

    def _browser_headers(self) -> dict:
        """Full Chrome 124 header set — makes requests look like a real browser."""
        return {
            "User-Agent": self._ua.random,
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,image/apng,*/*;q=0.8,"
                "application/signed-exchange;v=b3;q=0.7"
            ),
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Cache-Control": "max-age=0",
            "sec-ch-ua": '"Not/A)Brand";v="99", "Google Chrome";v="124", "Chromium";v="124"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "DNT": "1",
        }

    # ---- Lifecycle ----

    def __enter__(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=10.0),
            follow_redirects=True,
            headers=self._browser_headers(),
            verify=False,
        )
        return self

    def __exit__(self, *_args):
        if self._client and self._loop and not self._loop.is_closed():
            self._loop.run_until_complete(self._client.aclose())
        if self._loop and not self._loop.is_closed():
            self._loop.close()
        self._client = None
        self._loop = None

    # ---- HTTP helpers ----

    async def _async_get(self, url: str, params: Optional[dict] = None) -> httpx.Response:
        """Single async fetch with a rotated User-Agent per request."""
        headers = {"User-Agent": self._ua.random}
        response = await self._client.get(url, params=params, headers=headers)
        response.raise_for_status()
        return response

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
        reraise=True,
    )
    def _get(self, url: str, params: Optional[dict] = None) -> httpx.Response:
        """Synchronous wrapper — drives the async client through the private event loop."""
        return self._loop.run_until_complete(self._async_get(url, params))

    # ---- Utilities ----

    def _sleep(self, min_s: float = 1.5, max_s: float = 4.0):
        time.sleep(random.uniform(min_s, max_s))

    def _parse_html(self, html: str) -> BeautifulSoup:
        return BeautifulSoup(html, "lxml")

    # ---- Abstract ----

    @abstractmethod
    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list:
        """Return a list of RawLead or RawCompany objects."""
