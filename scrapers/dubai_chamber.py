"""
Dubai Chamber of Commerce Business Directory scraper.
https://www.dubaichamber.com/business-directory/

Searches by keyword, paginates via next-page links.
Uses httpx.AsyncClient (via BaseScraper) + BeautifulSoup.
Extracts: name, website, city, sector, employee_range.
"""
from urllib.parse import urljoin
from loguru import logger

from scrapers.base_scraper import BaseScraper, RawCompany

BASE_URL = "https://www.dubaichamber.com"
DIRECTORY_URL = f"{BASE_URL}/business-directory/"

_CATEGORY_MAP = {
    "aquaculture": "aquaculture",
    "fisheries": "aquaculture",
    "fish farm": "aquaculture",
    "seafood": "aquaculture",
    "marine": "aquaculture",
    "agriculture": "agriculture",
    "farming": "agriculture",
    "agribusiness": "agriculture",
    "horticulture": "agriculture",
    "crop": "agriculture",
    "agri": "agriculture",
    "food": "food",
    "beverage": "food",
    "fmcg": "food",
    "food processing": "food",
    "food production": "food",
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
    "div.member-card, div.business-card, div.company-card",
    "article.member, article.company, article.business",
    "li.member-item, li.company-item, li.business-item",
    "div.listing-item, div.directory-item, div.result-item",
    # Liferay-specific: only match short class names, not the long lfr- layout IDs
    "div.member-listing, div.company-listing, div.business-listing",
]

# Sentinel text present on the homepage after redirect — signals we're on the wrong page
_HOMEPAGE_SENTINELS = [
    "dcc-bussiness-inner",
    "smartapp-banner",
    "counter-card-container",
]


def _map_category(text: str, fallback: str) -> str:
    lower = text.lower()
    for key, sector in _CATEGORY_MAP.items():
        if key in lower:
            return sector
    return fallback


def _is_homepage(soup) -> bool:
    html = str(soup)[:5000]
    return any(s in html for s in _HOMEPAGE_SENTINELS)


def _find_cards(soup):
    if _is_homepage(soup):
        return []
    for sel in _CARD_SELECTORS:
        cards = soup.select(sel)
        if cards:
            return cards
    return []


def _parse_card(card, sector: str, keyword: str, source: str) -> RawCompany | None:
    try:
        name_el = (
            card.select_one("h2, h3, h4")
            or card.select_one(".name, .company-name, .member-name, .title")
            or card.select_one("[class*='name'], [class*='title']")
        )
        name = name_el.get_text(strip=True) if name_el else ""
        if not name or len(name) < 2:
            return None

        website = ""
        for a in card.select("a[href]"):
            href = a["href"]
            if href.startswith("http") and "dubaichamber.com" not in href:
                website = href
                break

        city_el = card.select_one(
            ".location, .address, .city, [class*='location'], [class*='address'], [class*='city']"
        )
        city = city_el.get_text(strip=True) if city_el else "Dubai"
        if not city or city.lower() in ("uae", "united arab emirates"):
            city = "Dubai"

        cat_el = card.select_one(
            ".category, .industry, .sector, .type, [class*='category'], [class*='industry']"
        )
        category_text = cat_el.get_text(strip=True) if cat_el else keyword
        mapped_sector = _map_category(category_text, sector)

        emp_el = card.select_one(
            ".employees, .size, .staff, [class*='employee'], [class*='size'], [class*='staff']"
        )
        employee_range = emp_el.get_text(strip=True) if emp_el else ""

        link_el = card.select_one(
            "a[href*='/business/'], a[href*='/member/'], a[href*='/company/'], h2 a, h3 a"
        )
        profile_url = ""
        if link_el and link_el.get("href"):
            href = link_el["href"]
            profile_url = href if href.startswith("http") else urljoin(BASE_URL, href)

        return RawCompany(
            name=name,
            source=source,
            source_url=profile_url or DIRECTORY_URL,
            website=website,
            city=city,
            sector=mapped_sector,
            employee_range=employee_range,
            raw_data={"keyword": keyword, "category": category_text, "platform": source},
        )
    except Exception as exc:
        logger.debug(f"[{source}] card parse error: {exc}")
        return None


def _next_page_url(soup, base: str) -> str | None:
    el = soup.select_one(
        "a.next, a[rel='next'], li.next > a, .pagination .next > a, "
        "a[aria-label='Next'], a[aria-label='Next page']"
    )
    if not el:
        return None
    href = el.get("href", "")
    if not href or href in ("#", "javascript:void(0)"):
        return None
    return href if href.startswith("http") else urljoin(base, href)


# ---------------------------------------------------------------------------
# Scraper class
# ---------------------------------------------------------------------------

class DubaiChamberScraper(BaseScraper):
    """Scrapes Dubai Chamber business directory for UAE company leads."""

    name = "dubai_chamber"

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawCompany]:
        results: list[RawCompany] = []
        seen: set[str] = set()

        for keyword in keywords:
            if len(results) >= max_results:
                break
            try:
                batch = self._scrape_keyword(keyword, sector, max_results - len(results), seen)
                results.extend(batch)
                logger.info(f"[DubaiChamber] '{keyword}' → {len(batch)} companies")
            except Exception as exc:
                logger.warning(f"[DubaiChamber] keyword='{keyword}' failed: {exc}")

        return results[:max_results]

    def _scrape_keyword(self, keyword: str, sector: str, limit: int, seen: set) -> list[RawCompany]:
        results: list[RawCompany] = []
        current_url = DIRECTORY_URL
        current_params: dict | None = {"keyword": keyword, "search": keyword}
        page_num = 1

        logger.info(f"[DubaiChamber] fetching keyword='{keyword}'")
        while len(results) < limit and page_num <= 15:
            try:
                resp = self._get(current_url, params=current_params)
                html = resp.text
            except Exception as exc:
                logger.warning(f"[DubaiChamber] fetch failed page {page_num}: {exc}")
                break

            soup = self._parse_html(html)

            if _is_homepage(soup):
                logger.error(
                    "[DubaiChamber] Directory URL redirected to the chamber homepage. "
                    "The public business directory has moved to an authenticated portal "
                    "(dcdigitalservices.dubaichamber.com). This scraper needs a new URL."
                )
                break

            cards = _find_cards(soup)

            if not cards:
                logger.warning(
                    f"[DubaiChamber] 0 cards on page {page_num} for '{keyword}'. "
                    f"Title: '{soup.title.string if soup.title else 'N/A'}'. "
                    f"Snippet: {html[:500]}"
                )
                break

            logger.info(f"[DubaiChamber] page={page_num} — {len(cards)} card(s) for '{keyword}'")
            for card in cards:
                company = _parse_card(card, sector, keyword, self.name)
                if company and company.name not in seen:
                    seen.add(company.name)
                    results.append(company)
                elif company:
                    logger.debug(f"[DubaiChamber] duplicate skipped: {company.name}")

            next_url = _next_page_url(soup, BASE_URL)
            if not next_url:
                logger.debug(f"[DubaiChamber] no next-page link after page {page_num}")
                break
            logger.debug(f"[DubaiChamber] next page → {next_url}")
            current_url = next_url
            current_params = None
            page_num += 1
            self._sleep()

        logger.info(f"[DubaiChamber] keyword='{keyword}' done — {len(results)} result(s)")
        return results
