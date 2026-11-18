"""
Gulfood exhibitor directory scraper.
https://www.gulfood.com/exhibitors

Gulfood returns 301 redirects on some paths — handled gracefully via
follow_redirects=True in BaseScraper, with fallback to empty on failure.

Covers sectors: food, aquaculture, agriculture.
Tries __NEXT_DATA__ JSON first, then falls back to HTML card parsing.
"""
import json
from urllib.parse import urljoin, quote
from loguru import logger

from scrapers.base_scraper import BaseScraper, RawCompany

BASE_URL = "https://www.gulfood.com"
EXHIBITORS_URL = f"{BASE_URL}/exhibitors"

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
    "crop": "agriculture",
    "food": "food",
    "beverage": "food",
    "fmcg": "food",
    "food process": "food",
    "food tech": "food",
    "dairy": "food",
    "bakery": "food",
    "confectionery": "food",
    "meat": "food",
    "packaging": "food",
}

_CARD_SELECTORS = [
    "div.exhibitor-card",
    "article.exhibitor",
    "li.exhibitor-item",
    "div[class*='exhibitor']",
    "div[class*='ExhibitorCard']",
    "div.company-card",
    "div[class*='CompanyCard']",
    "div.result-item",
    "div.listing-item",
]


def _map_sector(text: str, fallback: str) -> str:
    lower = text.lower()
    for key, sector in _SECTOR_MAP.items():
        if key in lower:
            return sector
    return fallback


def _extract_from_next_data(soup, sector: str, keyword: str) -> list[RawCompany]:
    results = []
    for script in soup.select("script#__NEXT_DATA__, script[type='application/json']"):
        try:
            data = json.loads(script.string or "")
            for item in _walk_for_exhibitors(data):
                company = _build_from_dict(item, sector, keyword)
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


def _build_from_dict(item: dict, sector: str, keyword: str) -> RawCompany | None:
    try:
        name = (
            item.get("name") or item.get("companyName") or item.get("exhibitorName")
            or item.get("company") or item.get("title") or ""
        )
        if not name or len(name) < 2:
            return None

        category = str(item.get("category") or item.get("sector") or item.get("productCategory") or keyword)
        mapped_sector = _map_sector(category, sector)

        city = str(item.get("city") or item.get("emirate") or "Dubai")
        if city.lower() in ("uae", "united arab emirates", "ae", ""):
            city = "Dubai"

        website = str(item.get("website") or item.get("websiteUrl") or item.get("url") or "")
        profile_url = str(item.get("profileUrl") or item.get("exhibitorUrl") or "")

        return RawCompany(
            name=name,
            source="gulfood",
            source_url=profile_url if profile_url.startswith("http") else EXHIBITORS_URL,
            website=website,
            city=city,
            sector=mapped_sector,
            employee_range="",
            raw_data={
                "keyword": keyword,
                "category": category,
                "platform": "gulfood.com",
                "stand": item.get("stand") or item.get("booth") or "",
            },
        )
    except Exception as exc:
        logger.debug(f"[Gulfood] dict build error: {exc}")
        return None


def _extract_from_cards(soup, sector: str, keyword: str) -> list[RawCompany]:
    results = []
    for sel in _CARD_SELECTORS:
        cards = soup.select(sel)
        if not cards:
            continue
        for card in cards:
            company = _parse_html_card(card, sector, keyword)
            if company:
                results.append(company)
        if results:
            break
    return results


def _parse_html_card(card, sector: str, keyword: str) -> RawCompany | None:
    try:
        name_el = (
            card.select_one("h2, h3, h4")
            or card.select_one(".name, .company-name, .exhibitor-name, [class*='name']")
        )
        name = name_el.get_text(strip=True) if name_el else ""
        if not name or len(name) < 2:
            return None

        cat_el = card.select_one(
            ".category, .sector, .product-type, [class*='category'], [class*='sector']"
        )
        category = cat_el.get_text(strip=True) if cat_el else keyword
        mapped_sector = _map_sector(category, sector)

        website = ""
        for a in card.select("a[href]"):
            href = a.get("href", "")
            if href.startswith("http") and "gulfood.com" not in href:
                website = href
                break

        link_el = card.select_one("a[href*='/exhibitor'], a[href*='/company'], h2 a, h3 a")
        profile_url = ""
        if link_el:
            href = link_el.get("href", "")
            profile_url = href if href.startswith("http") else urljoin(BASE_URL, href)

        return RawCompany(
            name=name,
            source="gulfood",
            source_url=profile_url or EXHIBITORS_URL,
            website=website,
            city="Dubai",
            sector=mapped_sector,
            employee_range="",
            raw_data={"keyword": keyword, "category": category, "platform": "gulfood.com"},
        )
    except Exception as exc:
        logger.debug(f"[Gulfood] HTML card parse error: {exc}")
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


class GulfoodScraper(BaseScraper):
    """
    Scrapes Gulfood exhibitor directory.
    Handles 301 redirects gracefully — returns empty list on inaccessible pages.
    """

    name = "gulfood"

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawCompany]:
        results: list[RawCompany] = []
        seen: set[str] = set()

        logger.info(f"[Gulfood] starting sector='{sector}'")
        for keyword in keywords:
            if len(results) >= max_results:
                break
            try:
                batch = self._scrape_keyword(keyword, sector, max_results - len(results), seen)
                results.extend(batch)
                logger.info(f"[Gulfood] '{keyword}' → {len(batch)} companies")
            except Exception as exc:
                logger.warning(f"[Gulfood] keyword='{keyword}' failed: {exc}")

        return results[:max_results]

    def _scrape_keyword(self, keyword: str, sector: str, limit: int, seen: set) -> list[RawCompany]:
        results: list[RawCompany] = []
        current_url = f"{EXHIBITORS_URL}?keyword={quote(keyword)}&q={quote(keyword)}"
        page_num = 1

        logger.info(f"[Gulfood] fetching keyword='{keyword}'")
        while len(results) < limit and page_num <= 10:
            try:
                resp = self._get(current_url)
                html = resp.text
                final_url = str(resp.url)
                logger.debug(
                    f"[Gulfood] page={page_num} status={resp.status_code} "
                    f"final_url={final_url} "
                    f"title='{self._parse_html(html).title.string if self._parse_html(html).title else 'N/A'}'"
                )
            except Exception as exc:
                logger.warning(f"[Gulfood] fetch failed page {page_num} (may be redirect block): {exc}")
                break

            soup = self._parse_html(html)

            companies = _extract_from_next_data(soup, sector, keyword)
            logger.debug(f"[Gulfood] page={page_num} __NEXT_DATA__ → {len(companies)}")

            if not companies:
                companies = _extract_from_cards(soup, sector, keyword)
                logger.debug(f"[Gulfood] page={page_num} HTML cards → {len(companies)}")

            if not companies:
                logger.warning(
                    f"[Gulfood] 0 results on page {page_num} for '{keyword}'. "
                    f"Snippet: {html[:500]}"
                )
                break

            logger.info(f"[Gulfood] page={page_num} → {len(companies)} company(ies) for '{keyword}'")
            for company in companies:
                if company.name not in seen:
                    seen.add(company.name)
                    results.append(company)

            next_url = _next_page_url(soup)
            if not next_url:
                break
            current_url = next_url
            page_num += 1
            self._sleep()

        logger.info(f"[Gulfood] keyword='{keyword}' done — {len(results)} result(s)")
        return results
