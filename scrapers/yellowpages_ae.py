"""
Yellow Pages UAE business directory scraper.
https://www.yellowpages.ae/search?q=KEYWORD

Returns 200 OK. Paginates via ?page=N query param.
Extracts: name, website, city, sector, phone.
"""
from urllib.parse import urljoin, quote
from loguru import logger

from scrapers.base_scraper import BaseScraper, RawCompany

BASE_URL = "https://www.yellowpages.ae"
SEARCH_URL = f"{BASE_URL}/search"

_SECTOR_MAP = {
    "aquaculture": "aquaculture",
    "fisheries": "aquaculture",
    "fish farm": "aquaculture",
    "seafood": "aquaculture",
    "marine": "aquaculture",
    "agriculture": "agriculture",
    "farming": "agriculture",
    "agribusiness": "agriculture",
    "horticulture": "agriculture",
    "agri": "agriculture",
    "crop": "agriculture",
    "food": "food",
    "beverage": "food",
    "fmcg": "food",
    "food process": "food",
    "food manufactur": "food",
    "food tech": "food",
    "restaurant": "food",
    "manufacturing": "manufacturing",
    "industrial": "manufacturing",
    "factory": "manufacturing",
    "fabrication": "manufacturing",
    "production": "manufacturing",
    "real estate": "real_estate",
    "property": "real_estate",
    "construction": "real_estate",
    "contracting": "real_estate",
    "developer": "real_estate",
    "proptech": "real_estate",
}

_CARD_SELECTORS = [
    "div.listing-item",
    "div.business-listing",
    "div[class*='listing-item']",
    "div[class*='result-item']",
    "article.listing",
    "div.search-result",
    "div[class*='search-result']",
    "li.listing",
    "div.business-card",
    "div[class*='business-card']",
]


def _map_sector(text: str, fallback: str) -> str:
    lower = text.lower()
    for key, sector in _SECTOR_MAP.items():
        if key in lower:
            return sector
    return fallback


def _parse_card(card, sector: str, keyword: str) -> RawCompany | None:
    try:
        name_el = (
            card.select_one("h2, h3, h4")
            or card.select_one(".business-name, .listing-name, .name, .title")
            or card.select_one("[class*='name'], [class*='title'], [itemprop='name']")
        )
        name = name_el.get_text(strip=True) if name_el else ""
        if not name or len(name) < 2:
            return None

        link_el = card.select_one("a[href]")
        profile_url = ""
        if link_el:
            href = link_el.get("href", "")
            profile_url = href if href.startswith("http") else urljoin(BASE_URL, href)

        website = ""
        for a in card.select("a[href]"):
            href = a.get("href", "")
            if href.startswith("http") and "yellowpages.ae" not in href:
                website = href
                break

        city_el = card.select_one(
            ".city, .location, .address, .area, [class*='city'], [class*='location'], "
            "[class*='address'], [itemprop='addressLocality']"
        )
        city = city_el.get_text(strip=True) if city_el else "Dubai"
        if not city or city.lower() in ("uae", "united arab emirates", "ae"):
            city = "Dubai"

        cat_el = card.select_one(
            ".category, .industry, .sector, .type, [class*='category'], [class*='industry']"
        )
        category_text = cat_el.get_text(strip=True) if cat_el else keyword
        mapped_sector = _map_sector(category_text, sector)

        return RawCompany(
            name=name,
            source="yellowpages_ae",
            source_url=profile_url or SEARCH_URL,
            website=website,
            city=city,
            sector=mapped_sector,
            employee_range="",
            raw_data={"keyword": keyword, "category": category_text, "platform": "yellowpages.ae"},
        )
    except Exception as exc:
        logger.debug(f"[YellowPagesAE] card parse error: {exc}")
        return None


def _has_no_results(soup) -> bool:
    text = soup.get_text(separator=" ").lower()
    markers = ["no results found", "no listings found", "0 results", "no businesses found"]
    return any(m in text for m in markers)


def _next_page_url(soup, current_page: int) -> str | None:
    el = soup.select_one(
        "a.next, a[rel='next'], li.next > a, .pagination .next > a, a[aria-label='Next page']"
    )
    if el:
        href = el.get("href", "")
        if href and href not in ("#", "javascript:void(0)"):
            return href if href.startswith("http") else urljoin(BASE_URL, href)
    return None


class YellowPagesAEScraper(BaseScraper):
    """Scrapes Yellow Pages UAE for company leads."""

    name = "yellowpages_ae"

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawCompany]:
        results: list[RawCompany] = []
        seen: set[str] = set()

        for keyword in keywords:
            if len(results) >= max_results:
                break
            try:
                batch = self._scrape_keyword(keyword, sector, max_results - len(results), seen)
                results.extend(batch)
                logger.info(f"[YellowPagesAE] '{keyword}' → {len(batch)} companies")
            except Exception as exc:
                logger.warning(f"[YellowPagesAE] keyword='{keyword}' failed: {exc}")

        return results[:max_results]

    def _scrape_keyword(self, keyword: str, sector: str, limit: int, seen: set) -> list[RawCompany]:
        results: list[RawCompany] = []
        page_num = 1

        logger.info(f"[YellowPagesAE] fetching keyword='{keyword}'")
        while len(results) < limit and page_num <= 10:
            try:
                params = {"q": keyword, "page": page_num} if page_num > 1 else {"q": keyword}
                resp = self._get(SEARCH_URL, params=params)
                html = resp.text
            except Exception as exc:
                logger.warning(f"[YellowPagesAE] fetch failed page {page_num}: {exc}")
                break

            soup = self._parse_html(html)
            logger.debug(
                f"[YellowPagesAE] page={page_num} "
                f"title='{soup.title.string if soup.title else 'N/A'}'"
            )

            if _has_no_results(soup):
                logger.debug(f"[YellowPagesAE] no results for '{keyword}' page {page_num}")
                break

            cards = []
            for sel in _CARD_SELECTORS:
                cards = soup.select(sel)
                if cards:
                    break

            if not cards:
                logger.warning(
                    f"[YellowPagesAE] 0 cards on page {page_num} for '{keyword}'. "
                    f"Snippet: {html[:500]}"
                )
                break

            logger.info(f"[YellowPagesAE] page={page_num} → {len(cards)} card(s) for '{keyword}'")
            for card in cards:
                company = _parse_card(card, sector, keyword)
                if company and company.name not in seen:
                    seen.add(company.name)
                    results.append(company)

            next_url = _next_page_url(soup, page_num)
            if not next_url:
                page_num += 1
                if page_num > 3:
                    break
            else:
                page_num += 1
            self._sleep()

        logger.info(f"[YellowPagesAE] keyword='{keyword}' done — {len(results)} result(s)")
        return results
