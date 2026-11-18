"""
Gulfood Exhibitors scraper.
https://www.gulfood.com/exhibitors
Gulfood is the world's largest annual food & beverage trade show (Dubai).
Exhibitors are food-tech, retail, FMCG, and supply chain companies — strong IT services prospects.
"""
import json
import re
from urllib.parse import urljoin, urlencode
from loguru import logger
from scrapers.base_scraper import BaseScraper, RawLead

BASE_URL = "https://www.gulfood.com"
EXHIBITORS_URL = f"{BASE_URL}/exhibitors"

# Gulfood uses the Grip events platform internally.
# Common API patterns for Grip-based trade show directories:
GRIP_API_CANDIDATES = [
    f"{BASE_URL}/api/exhibitors",
    f"{BASE_URL}/api/v1/exhibitors",
    f"{BASE_URL}/en/exhibitors/search",
    "https://grip.events/api/gulfood/exhibitors",
]

SECTOR_MAP = {
    "technology": "saas",
    "software": "saas",
    "it": "saas",
    "digital": "saas",
    "fintech": "fintech",
    "payment": "fintech",
    "logistics": "logistics",
    "supply chain": "logistics",
    "transport": "logistics",
    "cold chain": "logistics",
    "food tech": "saas",
    "foodtech": "saas",
    "e-commerce": "ecommerce",
    "retail": "ecommerce",
    "health": "healthtech",
    "nutrition": "healthtech",
}

_TECH_PATTERN = re.compile(
    r"\b(ERP|SAP|Oracle|Salesforce|CRM|WMS|TMS|Cloud|SaaS|AI|IoT|Blockchain|"
    r"AWS|Azure|GCP|Python|React|Node\.js)\b",
    re.IGNORECASE,
)


def _map_sector(category: str) -> str:
    cat_lower = category.lower()
    for key, sector in SECTOR_MAP.items():
        if key in cat_lower:
            return sector
    return "ecommerce"  # default for Gulfood exhibitors


class GulfoodScraper(BaseScraper):
    """Scrapes Gulfood exhibitor directory for UAE/MENA food-tech and retail leads."""

    name = "gulfood"
    base_url = EXHIBITORS_URL

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawLead]:
        leads: list[RawLead] = []
        seen: set[str] = set()

        for keyword in keywords:
            try:
                batch = self._scrape_keyword(sector, keyword, max_results - len(leads), seen)
                leads.extend(batch)
                if len(leads) >= max_results:
                    break
            except Exception as exc:
                logger.warning(f"[Gulfood] keyword={keyword!r} error: {exc}")
            self._sleep(2.0, 4.0)

        return leads[:max_results]

    def _scrape_keyword(self, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        results = self._try_json_api(sector, keyword, limit, seen)
        if results:
            return results
        return self._scrape_html(sector, keyword, limit, seen)

    def _try_json_api(self, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        for api_url in GRIP_API_CANDIDATES:
            try:
                resp = self._client.get(
                    api_url,
                    params={"q": keyword, "search": keyword, "page": 1, "per_page": 50},
                    headers={**self._default_headers(), "Accept": "application/json, text/javascript, */*"},
                )
                if resp.status_code != 200:
                    continue
                try:
                    data = resp.json()
                except Exception:
                    continue

                exhibitors = (
                    data.get("exhibitors")
                    or data.get("results")
                    or data.get("data")
                    or (data if isinstance(data, list) else [])
                )
                if not exhibitors:
                    continue

                results = []
                for ex in exhibitors:
                    lead = self._build_from_json(ex, sector, keyword)
                    if lead and lead.company_name not in seen:
                        seen.add(lead.company_name)
                        results.append(lead)
                        if len(results) >= limit:
                            break

                if results:
                    logger.info(f"[Gulfood] JSON API: {len(results)} results for '{keyword}'")
                    return results

            except Exception as exc:
                logger.debug(f"[Gulfood] API {api_url} failed: {exc}")

        return []

    def _scrape_html(self, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        results = []
        page = 1

        while len(results) < limit and page <= 10:
            params = {"keyword": keyword, "search": keyword, "page": page}
            try:
                resp = self._get(EXHIBITORS_URL, params=params)
                soup = self._parse_html(resp.text)

                # Check for embedded JSON (Next.js / React apps)
                for script in soup.select("script#__NEXT_DATA__, script[type='application/json']"):
                    try:
                        page_data = json.loads(script.string or "")
                        exhibitors = self._walk_for_exhibitors(page_data)
                        for ex in exhibitors:
                            lead = self._build_from_json(ex, sector, keyword)
                            if lead and lead.company_name not in seen:
                                seen.add(lead.company_name)
                                results.append(lead)
                    except Exception:
                        pass

                if results:
                    break  # Got data from embedded JSON

                # Standard HTML card parsing
                cards = (
                    soup.select("div.exhibitor-card, article.exhibitor, li.exhibitor-item")
                    or soup.select("div[class*='exhibitor'], li[class*='exhibitor']")
                    or soup.select("div.company-card, div.participant-card")
                )

                if not cards:
                    break

                for card in cards:
                    lead = self._parse_html_card(card, sector, keyword)
                    if lead and lead.company_name not in seen:
                        seen.add(lead.company_name)
                        results.append(lead)

                next_btn = soup.select_one("a.next, a[rel='next'], .pagination .next")
                if not next_btn:
                    break

                page += 1
                self._sleep(2.0, 4.0)
            except Exception as exc:
                logger.debug(f"[Gulfood] HTML page {page} error: {exc}")
                break

        return results

    def _walk_for_exhibitors(self, obj) -> list[dict]:
        """Recursively find exhibitor/company arrays in Next.js page data."""
        found = []
        if isinstance(obj, list) and obj and isinstance(obj[0], dict):
            if any(k in obj[0] for k in ("name", "companyName", "exhibitorName")):
                return obj
        if isinstance(obj, dict):
            for v in obj.values():
                found.extend(self._walk_for_exhibitors(v))
        elif isinstance(obj, list):
            for item in obj:
                found.extend(self._walk_for_exhibitors(item))
        return found

    def _build_from_json(self, ex: dict, sector: str, keyword: str) -> RawLead | None:
        try:
            name = (
                ex.get("name") or ex.get("companyName") or ex.get("exhibitorName")
                or ex.get("company") or ex.get("title") or ""
            )
            if not name:
                return None

            category = ex.get("category") or ex.get("sector") or ex.get("productCategory") or keyword
            mapped_sector = _map_sector(str(category))
            country = ex.get("country") or ex.get("location") or ex.get("nationality") or "UAE"
            website = ex.get("website") or ex.get("websiteUrl") or ex.get("url") or ""
            description = ex.get("description") or ex.get("about") or ex.get("profile") or f"{name} — {category}"
            stand = ex.get("stand") or ex.get("booth") or ex.get("hallStand") or ""

            profile_url = ex.get("profileUrl") or ex.get("exhibitorUrl") or ""
            if profile_url and not profile_url.startswith("http"):
                profile_url = urljoin(BASE_URL, profile_url)

            techs = _TECH_PATTERN.findall(f"{category} {description}")

            location = country if "UAE" in country or "Dubai" in country else f"{country} / Dubai, UAE"

            return RawLead(
                company_name=name,
                source=self.name,
                source_url=profile_url or website or EXHIBITORS_URL,
                sector=mapped_sector,
                job_title="",
                job_url="",
                location=location,
                description=str(description)[:500],
                technologies=list(set(techs)),
                raw_data={
                    "keyword": keyword,
                    "platform": "gulfood",
                    "category": category,
                    "website": website,
                    "stand": stand,
                    "event": "Gulfood",
                },
            )
        except Exception as exc:
            logger.debug(f"[Gulfood] JSON build error: {exc}")
            return None

    def _parse_html_card(self, card, sector: str, keyword: str) -> RawLead | None:
        try:
            name_el = card.select_one("h2, h3, h4, .name, .company-name, [class*='name']")
            link_el = card.select_one("a[href*='/exhibitor'], a[href*='/company'], h2 a, h3 a")
            category_el = card.select_one(".category, .sector, .product-type, [class*='category']")
            country_el = card.select_one(".country, .location, .nationality, [class*='country']")
            desc_el = card.select_one("p.description, p.about, .summary")

            company_name = name_el.get_text(strip=True) if name_el else ""
            if not company_name:
                return None

            category = category_el.get_text(strip=True) if category_el else keyword
            mapped_sector = _map_sector(category)
            country = country_el.get_text(strip=True) if country_el else "UAE"
            description = desc_el.get_text(strip=True) if desc_el else f"{company_name} — {category}"

            profile_url = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                profile_url = href if href.startswith("http") else urljoin(BASE_URL, href)

            techs = _TECH_PATTERN.findall(f"{category} {description}")
            location = country if "UAE" in country or "Dubai" in country else f"{country} / Dubai, UAE"

            return RawLead(
                company_name=company_name,
                source=self.name,
                source_url=profile_url or EXHIBITORS_URL,
                sector=mapped_sector,
                job_title="",
                job_url="",
                location=location,
                description=description[:500],
                technologies=list(set(techs)),
                raw_data={"keyword": keyword, "platform": "gulfood", "category": category, "event": "Gulfood"},
            )
        except Exception as exc:
            logger.debug(f"[Gulfood] HTML card parse error: {exc}")
            return None
