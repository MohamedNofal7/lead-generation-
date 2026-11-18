"""
Zawya UAE company search scraper.
https://www.zawya.com/en/company/search
Zawya is a Reuters-owned MENA business intelligence platform with UAE company profiles.
Tries the JSON API endpoint first; falls back to HTML parsing.
"""
import re
from urllib.parse import quote
from loguru import logger
from scrapers.base_scraper import BaseScraper, RawLead

BASE_URL = "https://www.zawya.com"
SEARCH_URL = f"{BASE_URL}/en/company/search"

# Zawya often exposes a JSON search endpoint at a path like /api/v1/companies/search
# or embeds search results as JSON in the page. We try both.
API_CANDIDATES = [
    f"{BASE_URL}/api/v1/companies/search",
    f"{BASE_URL}/en/company/search/api",
    f"{BASE_URL}/api/companies",
]

SECTOR_KEYWORD_MAP = {
    "Technology": "saas",
    "Software": "saas",
    "IT Services": "saas",
    "Financial Services": "fintech",
    "Banking": "fintech",
    "Insurance": "fintech",
    "Healthcare": "healthtech",
    "Pharmaceuticals": "healthtech",
    "E-Commerce": "ecommerce",
    "Retail": "ecommerce",
    "Logistics": "logistics",
    "Transportation": "logistics",
    "Real Estate": "real_estate_tech",
    "Education": "edtech",
    "Cybersecurity": "cybersecurity",
}

_TECH_PATTERN = re.compile(
    r"\b(AWS|Azure|GCP|Kubernetes|Docker|React|Node\.js|Python|Java|SAP|Oracle|"
    r"Salesforce|ERP|CRM|Cloud|SaaS|AI|Blockchain|IoT|Fintech)\b",
    re.IGNORECASE,
)


def _map_sector(industry: str) -> str:
    for key, sector in SECTOR_KEYWORD_MAP.items():
        if key.lower() in industry.lower():
            return sector
    return "saas"


class ZawyaScraper(BaseScraper):
    """Scrapes Zawya UAE company search for MENA region business leads."""

    name = "zawya"
    base_url = SEARCH_URL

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
                logger.warning(f"[Zawya] keyword={keyword!r} error: {exc}")
            self._sleep(2.0, 4.0)

        return leads[:max_results]

    def _scrape_keyword(self, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        # Try JSON API first
        results = self._try_json_api(sector, keyword, limit, seen)
        if results:
            return results

        # Fall back to HTML scraping
        return self._scrape_html(sector, keyword, limit, seen)

    def _try_json_api(self, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        for api_url in API_CANDIDATES:
            try:
                resp = self._client.get(
                    api_url,
                    params={"q": keyword, "country": "AE", "page": 1, "per_page": min(50, limit)},
                    headers={**self._default_headers(), "Accept": "application/json"},
                )
                if resp.status_code != 200:
                    continue
                data = resp.json()

                companies = (
                    data.get("companies")
                    or data.get("results")
                    or data.get("data", {}).get("companies")
                    or []
                )
                if not companies:
                    continue

                results = []
                for company in companies:
                    lead = self._build_from_json(company, sector, keyword)
                    if lead and lead.company_name not in seen:
                        seen.add(lead.company_name)
                        results.append(lead)
                        if len(results) >= limit:
                            break

                if results:
                    logger.info(f"[Zawya] JSON API returned {len(results)} results for '{keyword}'")
                    return results

            except Exception as exc:
                logger.debug(f"[Zawya] JSON API {api_url} failed: {exc}")

        return []

    def _scrape_html(self, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        results = []
        page = 1

        while len(results) < limit and page <= 5:
            params = {"q": keyword, "country": "AE", "page": page}
            try:
                resp = self._get(SEARCH_URL, params=params)
                soup = self._parse_html(resp.text)

                cards = (
                    soup.select("div.company-card, article.company-result")
                    or soup.select("div[class*='company'], li[class*='company']")
                    or soup.select("div.search-result-item, div.result-item")
                )

                if not cards:
                    # Try to find JSON embedded in page script tags
                    import json
                    for script in soup.select("script[type='application/json'], script#__NEXT_DATA__"):
                        try:
                            page_data = json.loads(script.string or "")
                            companies = self._extract_from_next_data(page_data, keyword)
                            for c in companies:
                                lead = self._build_from_json(c, sector, keyword)
                                if lead and lead.company_name not in seen:
                                    seen.add(lead.company_name)
                                    results.append(lead)
                        except Exception:
                            pass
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
                self._sleep(2.5, 5.0)
            except Exception as exc:
                logger.debug(f"[Zawya] HTML page {page} error: {exc}")
                break

        return results

    def _extract_from_next_data(self, data: dict, keyword: str) -> list[dict]:
        """Walk Next.js __NEXT_DATA__ looking for company arrays."""
        results = []
        def _walk(obj):
            if isinstance(obj, list):
                for item in obj:
                    if isinstance(item, dict) and ("name" in item or "companyName" in item):
                        results.append(item)
                    else:
                        _walk(item)
            elif isinstance(obj, dict):
                for v in obj.values():
                    _walk(v)
        _walk(data)
        return results

    def _build_from_json(self, company: dict, sector: str, keyword: str) -> RawLead | None:
        try:
            name = (
                company.get("name")
                or company.get("companyName")
                or company.get("title")
                or ""
            )
            if not name:
                return None

            industry = company.get("industry") or company.get("sector") or company.get("category") or keyword
            mapped_sector = _map_sector(industry)
            location = (
                company.get("location")
                or company.get("country")
                or company.get("city")
                or "UAE"
            )
            website = company.get("website") or company.get("url") or company.get("websiteUrl") or ""
            description = company.get("description") or company.get("summary") or f"{name} — {industry}"
            profile_url = company.get("profileUrl") or company.get("slug") or ""
            if profile_url and not profile_url.startswith("http"):
                profile_url = f"{BASE_URL}{profile_url}"

            techs = _TECH_PATTERN.findall(f"{industry} {description}")

            return RawLead(
                company_name=name,
                source=self.name,
                source_url=profile_url or website or SEARCH_URL,
                sector=mapped_sector,
                job_title="",
                job_url="",
                location=location if "UAE" in location else f"{location}, UAE",
                description=str(description)[:500],
                technologies=list(set(techs)),
                raw_data={
                    "keyword": keyword,
                    "platform": "zawya",
                    "industry": industry,
                    "website": website,
                    "zawya_id": company.get("id", ""),
                },
            )
        except Exception as exc:
            logger.debug(f"[Zawya] JSON build error: {exc}")
            return None

    def _parse_html_card(self, card, sector: str, keyword: str) -> RawLead | None:
        try:
            name_el = card.select_one("h2, h3, h4, .company-name, .name, [class*='name']")
            link_el = card.select_one("a[href*='/company/'], h2 a, h3 a")
            industry_el = card.select_one(".industry, .sector, .category, [class*='industry']")
            location_el = card.select_one(".location, .country, .city, [class*='location']")
            desc_el = card.select_one("p, .description, .summary")

            company_name = name_el.get_text(strip=True) if name_el else ""
            if not company_name:
                return None

            industry = industry_el.get_text(strip=True) if industry_el else keyword
            mapped_sector = _map_sector(industry)
            location = location_el.get_text(strip=True) if location_el else "UAE"
            description = desc_el.get_text(strip=True) if desc_el else f"{company_name} — {industry}"

            profile_url = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                profile_url = href if href.startswith("http") else f"{BASE_URL}{href}"

            techs = _TECH_PATTERN.findall(f"{industry} {description}")

            return RawLead(
                company_name=company_name,
                source=self.name,
                source_url=profile_url or SEARCH_URL,
                sector=mapped_sector,
                job_title="",
                job_url="",
                location=location if "UAE" in location else f"{location}, UAE",
                description=description[:500],
                technologies=list(set(techs)),
                raw_data={"keyword": keyword, "platform": "zawya", "industry": industry},
            )
        except Exception as exc:
            logger.debug(f"[Zawya] HTML card parse error: {exc}")
            return None
