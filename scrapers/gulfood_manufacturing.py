"""
Gulfood Manufacturing 2025 exhibitor scraper.
POST https://exhibitors.gulfoodmanufacturing.com/gulfood-manufacturing-2025/Exhibitor/fetchExhibitors

Response is an HTML fragment. Paginate by incrementing `start` by 10
until the response body is empty. Returns all UAE exhibitors.
"""
from loguru import logger

from scrapers.base_scraper import BaseScraper, RawCompany

API_URL = "https://exhibitors.gulfoodmanufacturing.com/gulfood-manufacturing-2025/Exhibitor/fetchExhibitors"
PAGE_SIZE = 10

_SECTOR_MAP = {
    "food process": "food",
    "food manufactur": "food",
    "food tech": "food",
    "food packag": "food",
    "food": "food",
    "beverage": "food",
    "dairy": "food",
    "bakery": "food",
    "confectionery": "food",
    "ingredient": "food",
    "aquaculture": "aquaculture",
    "seafood": "aquaculture",
    "fish": "aquaculture",
    "real estate": "real_estate",
    "property": "real_estate",
    "manufactur": "manufacturing",
    "industrial": "manufacturing",
    "fabrication": "manufacturing",
    "machinery": "manufacturing",
    "equipment": "manufacturing",
    "automation": "manufacturing",
    "packaging": "manufacturing",
    "processing": "manufacturing",
    "engineering": "manufacturing",
    "technology": "manufacturing",
}


def _map_sector(raw: str) -> str:
    lower = raw.lower()
    for key, sector in _SECTOR_MAP.items():
        if key in lower:
            return sector
    return "manufacturing"


def _parse_cards(html: str) -> list[RawCompany]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    results = []

    for card in soup.select("h4.heading"):
        try:
            name = card.get_text(strip=True)
            if not name or len(name) < 2:
                continue

            container = card.find_parent(
                lambda tag: tag.name in ("div", "li", "article", "section")
                and tag != card
            )
            if container is None:
                container = soup

            country_el = container.find(
                "span", style=lambda s: s and "line-height:22px" in s.replace(" ", "")
            )
            country = country_el.get_text(strip=True) if country_el else "UAE"

            desc_p = container.select_one("p.list-group-item-text")
            description = ""
            if desc_p:
                span = desc_p.find("span")
                description = (span or desc_p).get_text(strip=True)

            raw_sector_text = ""
            sector_ul = container.select_one("ul.sector_block")
            if sector_ul:
                first_li = sector_ul.find("li")
                if first_li:
                    raw_sector_text = first_li.get_text(strip=True)

            sector = _map_sector(raw_sector_text)

            results.append(RawCompany(
                name=name,
                source="gulfood_manufacturing",
                source_url=API_URL,
                website="",
                city="Dubai",
                sector=sector,
                employee_range="",
                raw_data={
                    "country": country,
                    "description": description,
                    "raw_sector": raw_sector_text,
                    "platform": "gulfoodmanufacturing.com",
                },
            ))
        except Exception as exc:
            logger.debug(f"[GulfoodMfg] card parse error: {exc}")

    return results


class GulfoodManufacturingScraper(BaseScraper):
    """
    POSTs to the Gulfood Manufacturing 2025 exhibitor API.
    Paginates via start=0,10,20,... until an empty HTML response.
    Returns all UAE exhibitors regardless of keyword.
    """

    name = "gulfood_manufacturing"

    def scrape(self, sector: str, keywords: list[str], max_results: int = 500) -> list[RawCompany]:
        results: list[RawCompany] = []
        seen: set[str] = set()
        start = 0

        logger.info("[GulfoodMfg] fetching all UAE exhibitors")
        while True:
            payload = {
                "limit": PAGE_SIZE,
                "start": start,
                "cuntryId": "United Arab Emirates",
                "keyword_search": "",
            }
            try:
                html = self._post(API_URL, data=payload)
            except Exception as exc:
                logger.warning(f"[GulfoodMfg] POST failed start={start}: {exc}")
                break

            if not html or not html.strip():
                logger.debug(f"[GulfoodMfg] empty response at start={start} — done")
                break

            cards = _parse_cards(html)
            logger.debug(f"[GulfoodMfg] start={start} → {len(cards)} card(s)")

            if not cards:
                logger.warning(f"[GulfoodMfg] 0 cards parsed at start={start}. Snippet: {html[:300]}")
                break

            for company in cards:
                if company.name not in seen:
                    seen.add(company.name)
                    results.append(company)

            start += PAGE_SIZE
            self._sleep(1.0, 2.5)

        logger.info(f"[GulfoodMfg] done — {len(results)} total UAE exhibitors")
        return results

    def _post(self, url: str, data: dict) -> str:
        return self._loop.run_until_complete(self._async_post(url, data))

    async def _async_post(self, url: str, data: dict) -> str:
        import httpx
        headers = {"User-Agent": self._ua.random}
        resp = await self._client.post(url, data=data, headers=headers)
        resp.raise_for_status()
        return resp.text
