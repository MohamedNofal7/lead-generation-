"""
UAE Trade Show exhibitor scrapers — Gulfood and The Big 5.

Gulfood  (https://www.gulfood.com/exhibitors)   → food, agriculture, aquaculture
The Big 5 (https://thebig5.ae/exhibitors)        → manufacturing, real_estate

TradeShowScraper handles both sites; the active site is chosen from the
target sector. Tries embedded __NEXT_DATA__ JSON before falling back to
HTML card parsing.
Uses httpx.AsyncClient (via BaseScraper) + BeautifulSoup.
Extracts: name, website, city, sector, employee_range.
"""
import json
from urllib.parse import urljoin, quote
from loguru import logger

from scrapers.base_scraper import BaseScraper, RawCompany

# ---------------------------------------------------------------------------
# Site configuration
# ---------------------------------------------------------------------------

_SITES = {
    "gulfood": {
        "name": "Gulfood",
        "base_url": "https://www.gulfood.com",
        "exhibitors_url": "https://www.gulfood.com/exhibitors",
        "sectors": {"food", "aquaculture", "agriculture"},
        "default_city": "Dubai",
    },
    "big5": {
        "name": "The Big 5",
        "base_url": "https://thebig5.ae",
        "exhibitors_url": "https://thebig5.ae/exhibitors",
        "sectors": {"manufacturing", "real_estate"},
        "default_city": "Dubai",
    },
}

_SECTOR_MAP = {
    "aquaculture": "aquaculture",
    "fisheries": "aquaculture",
    "seafood": "aquaculture",
    "fish": "aquaculture",
    "marine": "aquaculture",
    "agriculture": "agriculture",
    "farming": "agriculture",
    "agri": "agriculture",
    "horticulture": "agriculture",
    "food": "food",
    "beverage": "food",
    "fmcg": "food",
    "food process": "food",
    "food tech": "food",
    "manufacturing": "manufacturing",
    "industrial": "manufacturing",
    "fabrication": "manufacturing",
    "building material": "manufacturing",
    "construction material": "manufacturing",
    "real estate": "real_estate",
    "property": "real_estate",
    "construction": "real_estate",
    "contracting": "real_estate",
    "infrastructure": "real_estate",
    "developer": "real_estate",
}

_CARD_SELECTORS = [
    "div.exhibitor-card, article.exhibitor, li.exhibitor-item",
    "div[class*='exhibitor'], li[class*='exhibitor']",
    "div.company-card, div.participant-card",
    "div[class*='card'][class*='exhib' i]",
    "div[class*='card'][class*='compan' i]",
    "div.result-item, div.listing-item",
]


def _map_sector(text: str, fallback: str) -> str:
    lower = text.lower()
    for key, sector in _SECTOR_MAP.items():
        if key in lower:
            return sector
    return fallback


def _pick_site(sector: str) -> str:
    for site_key, cfg in _SITES.items():
        if sector in cfg["sectors"]:
            return site_key
    return "gulfood" if sector in ("food", "aquaculture", "agriculture") else "big5"


# ---------------------------------------------------------------------------
# Extraction helpers
# ---------------------------------------------------------------------------

def _extract_from_json(soup, sector: str, keyword: str, source: str, default_city: str) -> list[RawCompany]:
    results = []
    for script in soup.select("script#__NEXT_DATA__, script[type='application/json']"):
        try:
            data = json.loads(script.string or "")
            for item in _walk_for_exhibitors(data):
                company = _build_from_dict(item, sector, keyword, source, default_city)
                if company:
                    results.append(company)
        except Exception:
            pass
        if results:
            break
    return results


def _walk_for_exhibitors(obj, depth: int = 0) -> list[dict]:
    if depth > 12:
        return []
    if isinstance(obj, list) and obj and isinstance(obj[0], dict):
        if set(obj[0].keys()) & {"name", "companyName", "exhibitorName", "title"}:
            return obj
    found = []
    if isinstance(obj, dict):
        for v in obj.values():
            found.extend(_walk_for_exhibitors(v, depth + 1))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_walk_for_exhibitors(item, depth + 1))
    return found


def _build_from_dict(item: dict, sector: str, keyword: str, source: str, default_city: str) -> RawCompany | None:
    try:
        name = (
            item.get("name") or item.get("companyName") or item.get("exhibitorName")
            or item.get("company") or item.get("title") or ""
        )
        if not name or len(name) < 2:
            return None

        category = str(item.get("category") or item.get("sector") or item.get("productCategory") or keyword)
        mapped_sector = _map_sector(category, sector)

        city = str(item.get("city") or item.get("emirate") or "")
        if not city or city.lower() in ("uae", "united arab emirates", "ae"):
            city = default_city

        website = str(item.get("website") or item.get("websiteUrl") or item.get("url") or "")
        employee_range = str(item.get("employeeRange") or item.get("employeeCount") or "")
        profile_url = str(item.get("profileUrl") or item.get("exhibitorUrl") or "")

        return RawCompany(
            name=name,
            source=source,
            source_url=profile_url if profile_url.startswith("http") else "",
            website=website,
            city=city,
            sector=mapped_sector,
            employee_range=employee_range,
            raw_data={
                "keyword": keyword,
                "category": category,
                "platform": source,
                "stand": item.get("stand") or item.get("booth") or "",
            },
        )
    except Exception as exc:
        logger.debug(f"[TradeShow] dict build error: {exc}")
        return None


def _extract_from_cards(soup, sector: str, keyword: str, source: str, site: dict, base_url: str) -> list[RawCompany]:
    results = []
    for sel in _CARD_SELECTORS:
        cards = soup.select(sel)
        if not cards:
            continue
        for card in cards:
            company = _parse_html_card(card, sector, keyword, source, site, base_url)
            if company:
                results.append(company)
        if results:
            break
    return results


def _parse_html_card(card, sector: str, keyword: str, source: str, site: dict, base_url: str) -> RawCompany | None:
    try:
        name_el = (
            card.select_one("h2, h3, h4")
            or card.select_one(".name, .company-name, .exhibitor-name, [class*='name']")
        )
        name = name_el.get_text(strip=True) if name_el else ""
        if not name or len(name) < 2:
            return None

        cat_el = card.select_one(
            ".category, .sector, .product-type, .product-category, [class*='category'], [class*='sector']"
        )
        category = cat_el.get_text(strip=True) if cat_el else keyword
        mapped_sector = _map_sector(category, sector)

        country_el = card.select_one(".country, .nationality, .location, [class*='country']")
        city = country_el.get_text(strip=True) if country_el else site["default_city"]
        if not city or city.lower() in ("uae", "united arab emirates", "ae"):
            city = site["default_city"]

        website = ""
        site_host = site["base_url"].split("//", 1)[1]
        for a in card.select("a[href]"):
            href = a["href"]
            if href.startswith("http") and site_host not in href:
                website = href
                break

        link_el = card.select_one(
            "a[href*='/exhibitor'], a[href*='/company'], a[href*='/participant'], h2 a, h3 a"
        )
        profile_url = ""
        if link_el and link_el.get("href"):
            href = link_el["href"]
            profile_url = href if href.startswith("http") else urljoin(base_url, href)

        emp_el = card.select_one(".employees, .size, .staff, [class*='employee'], [class*='size']")
        employee_range = emp_el.get_text(strip=True) if emp_el else ""

        return RawCompany(
            name=name,
            source=source,
            source_url=profile_url or site["exhibitors_url"],
            website=website,
            city=city,
            sector=mapped_sector,
            employee_range=employee_range,
            raw_data={"keyword": keyword, "category": category, "platform": source},
        )
    except Exception as exc:
        logger.debug(f"[TradeShow] HTML card parse error: {exc}")
        return None


def _next_page_url(soup, base_url: str) -> str | None:
    el = soup.select_one(
        "a.next, a[rel='next'], li.next > a, .pagination .next > a, a[aria-label='Next page']"
    )
    if not el:
        return None
    href = el.get("href", "")
    if not href or href in ("#", "javascript:void(0)"):
        return None
    return href if href.startswith("http") else urljoin(base_url, href)


# ---------------------------------------------------------------------------
# Scraper class
# ---------------------------------------------------------------------------

class TradeShowScraper(BaseScraper):
    """
    Scrapes exhibitor directories from Gulfood and The Big 5.
    Selects the relevant show automatically from the target sector.
    """

    name = "tradeshow"

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawCompany]:
        site_key = _pick_site(sector)
        site = _SITES[site_key]
        results: list[RawCompany] = []
        seen: set[str] = set()

        logger.info(f"[TradeShow] targeting {site['name']} for sector='{sector}'")

        for keyword in keywords:
            if len(results) >= max_results:
                break
            try:
                batch = self._scrape_keyword(site, site_key, keyword, sector, max_results - len(results), seen)
                results.extend(batch)
                logger.info(f"[TradeShow/{site['name']}] '{keyword}' → {len(batch)} companies")
            except Exception as exc:
                logger.warning(f"[TradeShow/{site['name']}] keyword='{keyword}' failed: {exc}")

        return results[:max_results]

    def _scrape_keyword(
        self, site: dict, site_key: str, keyword: str, sector: str, limit: int, seen: set
    ) -> list[RawCompany]:
        results: list[RawCompany] = []
        base_url = site["base_url"]
        source_name = f"tradeshow_{site_key}"
        current_url = (
            f"{site['exhibitors_url']}"
            f"?keyword={quote(keyword)}&search={quote(keyword)}&q={quote(keyword)}"
        )

        logger.info(f"[TradeShow/{site['name']}] fetching keyword='{keyword}'")
        page_num = 1
        while len(results) < limit and page_num <= 10:
            try:
                resp = self._get(current_url)
                html = resp.text
            except Exception as exc:
                logger.warning(f"[TradeShow/{site['name']}] fetch failed page {page_num}: {exc}")
                break

            soup = self._parse_html(html)
            logger.debug(
                f"[TradeShow/{site['name']}] page={page_num} "
                f"title='{soup.title.string if soup.title else 'N/A'}'"
            )

            companies = _extract_from_json(soup, sector, keyword, source_name, site["default_city"])
            logger.debug(f"[TradeShow/{site['name']}] page={page_num} JSON → {len(companies)}")

            if not companies:
                companies = _extract_from_cards(soup, sector, keyword, source_name, site, base_url)
                logger.debug(f"[TradeShow/{site['name']}] page={page_num} HTML → {len(companies)}")

            if not companies:
                logger.warning(
                    f"[TradeShow/{site['name']}] 0 results on page {page_num} for '{keyword}'. "
                    f"Snippet: {html[:500]}"
                )
                break

            logger.info(f"[TradeShow/{site['name']}] page={page_num} → {len(companies)} company(ies)")
            for company in companies:
                if company.name not in seen:
                    seen.add(company.name)
                    results.append(company)
                else:
                    logger.debug(f"[TradeShow/{site['name']}] duplicate skipped: {company.name}")

            next_url = _next_page_url(soup, base_url)
            if not next_url:
                logger.debug(f"[TradeShow/{site['name']}] no next page after page {page_num}")
                break
            logger.debug(f"[TradeShow/{site['name']}] next page → {next_url}")
            current_url = next_url
            page_num += 1
            self._sleep()

        logger.info(f"[TradeShow/{site['name']}] keyword='{keyword}' done — {len(results)} result(s)")
        return results
