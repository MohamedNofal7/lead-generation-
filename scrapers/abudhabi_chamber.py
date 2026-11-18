"""
Abu Dhabi Chamber of Commerce Business Directory scraper.
https://www.abudhabichamber.ae/

Probes candidate directory paths to find the live URL, then searches
by keyword and paginates via next-page links.
Uses httpx.AsyncClient (via BaseScraper) + BeautifulSoup.
Extracts: name, website, city, sector, employee_range.
"""
from urllib.parse import urljoin
from loguru import logger

from scrapers.base_scraper import BaseScraper, RawCompany

BASE_URL = "https://www.abudhabichamber.ae"

# Try these in order; use the first one that returns cards or a search input.
_DIRECTORY_PATHS = [
    "/membership/member-directory",
    "/members-directory",
    "/business-directory",
    "/find-a-member",
    "/our-members",
    "/en/membership/member-directory",
]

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
    "agri": "agriculture",
    "food": "food",
    "beverage": "food",
    "fmcg": "food",
    "food processing": "food",
    "food production": "food",
    "manufacturing": "manufacturing",
    "industrial": "manufacturing",
    "fabrication": "manufacturing",
    "production": "manufacturing",
    "real estate": "real_estate",
    "property": "real_estate",
    "construction": "real_estate",
    "contracting": "real_estate",
    "developer": "real_estate",
}

_CARD_SELECTORS = [
    "div.member-card, div.company-card, div.business-card",
    "article.member, article.company",
    "li.member-item, li.company-item",
    "div[class*='member-'], div[class*='company-']",
    "div.listing-item, div.directory-item, div.result-item",
    "div[class*='card']",
]

_SEARCH_SELECTORS = [
    "input[name='keyword']",
    "input[name='search']",
    "input[name='q']",
    "input[type='search']",
]


def _map_category(text: str, fallback: str) -> str:
    lower = text.lower()
    for key, sector in _CATEGORY_MAP.items():
        if key in lower:
            return sector
    return fallback


def _find_cards(soup):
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
            if href.startswith("http") and "abudhabichamber.ae" not in href:
                website = href
                break

        city_el = card.select_one(
            ".location, .address, .city, .emirate, "
            "[class*='location'], [class*='address'], [class*='city']"
        )
        city = city_el.get_text(strip=True) if city_el else "Abu Dhabi"
        if not city or city.lower() in ("uae", "united arab emirates"):
            city = "Abu Dhabi"

        cat_el = card.select_one(
            ".category, .industry, .sector, .type, [class*='category'], [class*='industry']"
        )
        category_text = cat_el.get_text(strip=True) if cat_el else keyword
        mapped_sector = _map_category(category_text, sector)

        emp_el = card.select_one(
            ".employees, .size, .staff, [class*='employee'], [class*='size']"
        )
        employee_range = emp_el.get_text(strip=True) if emp_el else ""

        link_el = card.select_one(
            "a[href*='/member'], a[href*='/company'], a[href*='/business'], h2 a, h3 a"
        )
        profile_url = ""
        if link_el and link_el.get("href"):
            href = link_el["href"]
            profile_url = href if href.startswith("http") else urljoin(BASE_URL, href)

        return RawCompany(
            name=name,
            source=source,
            source_url=profile_url or f"{BASE_URL}/members-directory",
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
        "a.next, a[rel='next'], li.next > a, .pagination .next > a, a[aria-label='Next']"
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

class AbuDhabiChamberScraper(BaseScraper):
    """Scrapes Abu Dhabi Chamber member directory for UAE company leads."""

    name = "abudhabi_chamber"

    def __init__(self):
        super().__init__()
        self._directory_url: str | None = None

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawCompany]:
        results: list[RawCompany] = []
        seen: set[str] = set()

        directory_url = self._resolve_directory()
        if not directory_url:
            logger.warning("[ADChamber] Could not find active directory — skipping.")
            return results

        for keyword in keywords:
            if len(results) >= max_results:
                break
            try:
                batch = self._scrape_keyword(directory_url, keyword, sector, max_results - len(results), seen)
                results.extend(batch)
                logger.info(f"[ADChamber] '{keyword}' → {len(batch)} companies")
            except Exception as exc:
                logger.warning(f"[ADChamber] keyword='{keyword}' failed: {exc}")

        return results[:max_results]

    def _resolve_directory(self) -> str | None:
        if self._directory_url:
            return self._directory_url

        logger.info(f"[ADChamber] probing {len(_DIRECTORY_PATHS)} candidate paths")
        for path in _DIRECTORY_PATHS:
            url = f"{BASE_URL}{path}"
            logger.debug(f"[ADChamber] trying → {url}")
            try:
                resp = self._get(url)
                soup = self._parse_html(resp.text)
                has_cards = bool(_find_cards(soup))
                has_search = bool(soup.select(",".join(_SEARCH_SELECTORS)))
                if has_cards or has_search:
                    logger.info(f"[ADChamber] active directory at {url} (cards={has_cards}, search={has_search})")
                    self._directory_url = url
                    return url
                logger.debug(f"[ADChamber] {url} — no cards/search found")
            except Exception as exc:
                logger.debug(f"[ADChamber] {url} failed: {exc}")
            self._sleep(1.0, 2.0)

        fallback = f"{BASE_URL}{_DIRECTORY_PATHS[0]}"
        logger.warning(f"[ADChamber] no active directory found — falling back to {fallback}")
        self._directory_url = fallback
        return fallback

    def _scrape_keyword(
        self, directory_url: str, keyword: str, sector: str, limit: int, seen: set
    ) -> list[RawCompany]:
        results: list[RawCompany] = []
        current_url = directory_url
        current_params: dict | None = {"keyword": keyword, "search": keyword, "q": keyword}
        page_num = 1

        logger.info(f"[ADChamber] fetching keyword='{keyword}'")
        while len(results) < limit and page_num <= 15:
            try:
                resp = self._get(current_url, params=current_params)
                html = resp.text
            except Exception as exc:
                logger.warning(f"[ADChamber] fetch failed page {page_num}: {exc}")
                break

            soup = self._parse_html(html)
            cards = _find_cards(soup)

            if not cards:
                logger.warning(
                    f"[ADChamber] 0 cards on page {page_num} for '{keyword}'. "
                    f"Title: '{soup.title.string if soup.title else 'N/A'}'. "
                    f"Snippet: {html[:500]}"
                )
                break

            logger.info(f"[ADChamber] page={page_num} — {len(cards)} card(s) for '{keyword}'")
            for card in cards:
                company = _parse_card(card, sector, keyword, self.name)
                if company and company.name not in seen:
                    seen.add(company.name)
                    results.append(company)
                elif company:
                    logger.debug(f"[ADChamber] duplicate skipped: {company.name}")

            next_url = _next_page_url(soup, BASE_URL)
            if not next_url:
                logger.debug(f"[ADChamber] no next-page link after page {page_num}")
                break
            current_url = next_url
            current_params = None
            page_num += 1
            self._sleep()

        logger.info(f"[ADChamber] keyword='{keyword}' done — {len(results)} result(s)")
        return results
