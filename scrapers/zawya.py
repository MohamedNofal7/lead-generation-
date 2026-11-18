"""
Zawya UAE company search scraper.
https://www.zawya.com/en/company/search

Zawya is a Reuters-owned MENA business intelligence platform.
Uses httpx.AsyncClient (via BaseScraper) + BeautifulSoup.
Tries HTML company cards first, then falls back to __NEXT_DATA__ JSON.
Extracts: name, website, city, sector, employee_range.
"""
import json
from urllib.parse import urljoin
from loguru import logger

from scrapers.base_scraper import BaseScraper, RawCompany

BASE_URL = "https://www.zawya.com"
SEARCH_URL = f"{BASE_URL}/en/company/search"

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
    "div.company-card, article.company-result, div.company-item",
    "div[class*='CompanyCard'], div[class*='company-card']",
    "div.search-result-item, div.result-item",
    "li.company-item, li[class*='company']",
    "div[class*='card'][class*='compan' i]",
]


def _map_sector(text: str, fallback: str) -> str:
    lower = text.lower()
    for key, sector in _SECTOR_MAP.items():
        if key in lower:
            return sector
    return fallback


def _extract_from_cards(soup, sector: str, keyword: str, source: str) -> list[RawCompany]:
    results = []
    for sel in _CARD_SELECTORS:
        cards = soup.select(sel)
        if not cards:
            continue
        for card in cards:
            company = _parse_card(card, sector, keyword, source)
            if company:
                results.append(company)
        if results:
            break
    return results


def _parse_card(card, sector: str, keyword: str, source: str) -> RawCompany | None:
    try:
        name_el = (
            card.select_one("h2, h3, h4")
            or card.select_one(".name, .company-name, .title, [class*='name']")
        )
        name = name_el.get_text(strip=True) if name_el else ""
        if not name or len(name) < 2:
            return None

        link_el = card.select_one("a[href*='/company/'], a[href*='/en/company/'], h2 a, h3 a")
        profile_url = ""
        if link_el and link_el.get("href"):
            href = link_el["href"]
            profile_url = href if href.startswith("http") else urljoin(BASE_URL, href)

        website = ""
        for a in card.select("a[href]"):
            href = a["href"]
            if href.startswith("http") and "zawya.com" not in href:
                website = href
                break

        industry_el = card.select_one(
            ".industry, .sector, .category, [class*='industry'], [class*='sector']"
        )
        industry = industry_el.get_text(strip=True) if industry_el else keyword
        mapped_sector = _map_sector(industry, sector)

        city_el = card.select_one(
            ".city, .location, .country, [class*='city'], [class*='location']"
        )
        city = city_el.get_text(strip=True) if city_el else "Dubai"
        if city.lower() in ("uae", "united arab emirates", "ae"):
            city = "Dubai"

        emp_el = card.select_one(
            ".employees, .staff, .headcount, [class*='employee'], [class*='size']"
        )
        employee_range = emp_el.get_text(strip=True) if emp_el else ""

        return RawCompany(
            name=name,
            source=source,
            source_url=profile_url or SEARCH_URL,
            website=website,
            city=city,
            sector=mapped_sector,
            employee_range=employee_range,
            raw_data={"keyword": keyword, "industry": industry, "platform": "zawya"},
        )
    except Exception as exc:
        logger.debug(f"[Zawya] card parse error: {exc}")
        return None


def _extract_from_next_data(soup, sector: str, keyword: str, source: str) -> list[RawCompany]:
    results = []
    for script in soup.select("script#__NEXT_DATA__, script[type='application/json']"):
        try:
            data = json.loads(script.string or "")
            items = _walk_for_companies(data)
            for item in items:
                company = _build_from_dict(item, sector, keyword, source)
                if company:
                    results.append(company)
        except Exception:
            pass
        if results:
            break
    return results


def _walk_for_companies(obj, depth: int = 0) -> list[dict]:
    if depth > 12:
        return []
    if isinstance(obj, list) and obj and isinstance(obj[0], dict):
        if any(k in obj[0] for k in ("name", "companyName", "title", "id")):
            return obj
    found = []
    if isinstance(obj, dict):
        for v in obj.values():
            found.extend(_walk_for_companies(v, depth + 1))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_walk_for_companies(item, depth + 1))
    return found


def _build_from_dict(item: dict, sector: str, keyword: str, source: str) -> RawCompany | None:
    try:
        name = item.get("name") or item.get("companyName") or item.get("title") or ""
        if not name or len(name) < 2:
            return None

        industry = item.get("industry") or item.get("sector") or item.get("category") or keyword
        mapped_sector = _map_sector(str(industry), sector)

        country = item.get("country") or item.get("location") or ""
        if country and country.lower() not in ("uae", "ae", "united arab emirates", ""):
            return None

        city = item.get("city") or item.get("emirate") or "Dubai"
        if str(city).lower() in ("uae", "united arab emirates", "ae"):
            city = "Dubai"

        website = item.get("website") or item.get("websiteUrl") or item.get("url") or ""
        employee_range = str(item.get("employeeRange") or item.get("employeeCount") or "")

        profile_slug = item.get("slug") or item.get("profileUrl") or ""
        profile_url = (
            profile_slug if profile_slug.startswith("http")
            else urljoin(BASE_URL, profile_slug) if profile_slug
            else SEARCH_URL
        )

        return RawCompany(
            name=name,
            source=source,
            source_url=profile_url,
            website=website,
            city=city,
            sector=mapped_sector,
            employee_range=employee_range,
            raw_data={"keyword": keyword, "industry": industry, "platform": "zawya", "id": item.get("id", "")},
        )
    except Exception as exc:
        logger.debug(f"[Zawya] dict build error: {exc}")
        return None


def _next_page_url(soup) -> str | None:
    el = soup.select_one(
        "a.next, a[rel='next'], li.next > a, .pagination .next > a, a[aria-label='Next page']"
    )
    if not el:
        return None
    href = el.get("href", "")
    if not href or href in ("#", "javascript:void(0)"):
        return None
    return href if href.startswith("http") else urljoin(BASE_URL, href)


# ---------------------------------------------------------------------------
# Scraper class
# ---------------------------------------------------------------------------

class ZawyaScraper(BaseScraper):
    """Scrapes Zawya UAE company search for MENA region business leads."""

    name = "zawya"

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawCompany]:
        results: list[RawCompany] = []
        seen: set[str] = set()

        for keyword in keywords:
            if len(results) >= max_results:
                break
            try:
                batch = self._scrape_keyword(keyword, sector, max_results - len(results), seen)
                results.extend(batch)
                logger.info(f"[Zawya] '{keyword}' → {len(batch)} companies")
            except Exception as exc:
                logger.warning(f"[Zawya] keyword='{keyword}' failed: {exc}")

        return results[:max_results]

    def _scrape_keyword(self, keyword: str, sector: str, limit: int, seen: set) -> list[RawCompany]:
        results: list[RawCompany] = []
        page_num = 1

        logger.info(f"[Zawya] fetching keyword='{keyword}'")
        while len(results) < limit and page_num <= 10:
            try:
                resp = self._get(SEARCH_URL, params={"q": keyword, "country": "AE", "page": page_num})
                html = resp.text
            except Exception as exc:
                logger.warning(f"[Zawya] fetch failed page {page_num}: {exc}")
                break

            soup = self._parse_html(html)
            logger.debug(f"[Zawya] page={page_num} title='{soup.title.string if soup.title else 'N/A'}'")

            companies = _extract_from_cards(soup, sector, keyword, self.name)
            logger.debug(f"[Zawya] page={page_num} HTML cards → {len(companies)}")

            if not companies:
                companies = _extract_from_next_data(soup, sector, keyword, self.name)
                logger.debug(f"[Zawya] page={page_num} __NEXT_DATA__ → {len(companies)}")

            if not companies:
                logger.warning(
                    f"[Zawya] 0 results on page {page_num} for '{keyword}'. "
                    f"Snippet: {html[:500]}"
                )
                break

            logger.info(f"[Zawya] page={page_num} → {len(companies)} company(ies) for '{keyword}'")
            for company in companies:
                if company.name not in seen:
                    seen.add(company.name)
                    results.append(company)
                else:
                    logger.debug(f"[Zawya] duplicate skipped: {company.name}")

            next_url = _next_page_url(soup)
            if not next_url:
                logger.debug(f"[Zawya] no next page after page {page_num}")
                break
            logger.debug(f"[Zawya] next page → {next_url}")
            page_num += 1
            self._sleep()

        logger.info(f"[Zawya] keyword='{keyword}' done — {len(results)} result(s)")
        return results
