"""
Dubai Chamber Business Directory scraper.
https://www.dubaichamber.com/business-directory/
Scrapes registered company listings by sector category.
"""
import re
from urllib.parse import urljoin, urlencode
from loguru import logger
from scrapers.base_scraper import BaseScraper, RawLead

BASE_URL = "https://www.dubaichamber.com"
DIRECTORY_URL = f"{BASE_URL}/business-directory/"

# Map Dubai Chamber categories to our internal sectors
CATEGORY_SECTOR_MAP = {
    "information technology": "saas",
    "software": "saas",
    "technology": "saas",
    "it services": "saas",
    "computer": "saas",
    "telecom": "saas",
    "financial": "fintech",
    "banking": "fintech",
    "insurance": "fintech",
    "fintech": "fintech",
    "payment": "fintech",
    "healthcare": "healthtech",
    "medical": "healthtech",
    "pharma": "healthtech",
    "health": "healthtech",
    "e-commerce": "ecommerce",
    "retail": "ecommerce",
    "trading": "ecommerce",
    "logistics": "logistics",
    "transport": "logistics",
    "shipping": "logistics",
    "freight": "logistics",
    "supply chain": "logistics",
    "real estate": "real_estate_tech",
    "property": "real_estate_tech",
    "education": "edtech",
    "training": "edtech",
    "security": "cybersecurity",
}

_TECH_PATTERN = re.compile(
    r"\b(AWS|Azure|GCP|Kubernetes|Docker|React|Node\.js|Python|Java|SAP|Oracle|"
    r"Salesforce|ERP|CRM|Cloud|SaaS|AI|Machine Learning|Blockchain)\b",
    re.IGNORECASE,
)


def _map_sector(category: str) -> str:
    cat_lower = category.lower()
    for key, sector in CATEGORY_SECTOR_MAP.items():
        if key in cat_lower:
            return sector
    return "saas"


class DubaiChamberScraper(BaseScraper):
    """Scrapes Dubai Chamber business directory for UAE company leads."""

    name = "dubai_chamber"
    base_url = DIRECTORY_URL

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
                logger.warning(f"[DubaiChamber] keyword={keyword!r} error: {exc}")
            self._sleep(2.0, 4.0)

        return leads[:max_results]

    def _scrape_keyword(self, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        results = []
        page = 1

        while len(results) < limit and page <= 10:
            params = {
                "keyword": keyword,
                "page": page,
            }
            try:
                resp = self._get(DIRECTORY_URL, params=params)
                soup = self._parse_html(resp.text)

                # Try multiple card selectors used by the directory
                cards = (
                    soup.select("div.business-card")
                    or soup.select("div.member-card")
                    or soup.select("article.company-item")
                    or soup.select("div.listing-item")
                    or soup.select("div.directory-item")
                    or soup.select("li.member-listing")
                )

                if not cards:
                    # Avoid matching Liferay layout/decorative elements from the homepage
                    # Only match short explicit class names, not lfr- prefixed layout wrappers
                    cards = soup.select(
                        "div.company-listing, div.member-listing, div.business-listing, "
                        "div.company-result, div.member-result"
                    )

                if not cards:
                    page_html = resp.text[:3000]
                    if any(s in page_html for s in ("dcc-bussiness-inner", "smartapp-banner", "counter-card-container")):
                        logger.error(
                            "[DubaiChamber] Directory URL redirected to the chamber homepage. "
                            "The public business directory has moved to an authenticated portal. "
                            "This scraper needs a new URL."
                        )
                    else:
                        logger.debug(f"[DubaiChamber] No cards found on page {page} for '{keyword}'")
                    break

                for card in cards:
                    lead = self._parse_card(card, sector, keyword)
                    if lead and lead.company_name not in seen:
                        seen.add(lead.company_name)
                        results.append(lead)

                # Check for next page
                next_btn = soup.select_one("a.next, a[rel='next'], li.next a, .pagination .next")
                if not next_btn:
                    break

                page += 1
                self._sleep(2.0, 4.0)
            except Exception as exc:
                logger.debug(f"[DubaiChamber] page {page} error: {exc}")
                break

        return results

    def _parse_card(self, card, sector: str, keyword: str) -> RawLead | None:
        try:
            name_el = (
                card.select_one("h2, h3, h4, .company-name, .member-name, .business-name, [class*='title']")
            )
            link_el = card.select_one("a[href*='/business/'], a[href*='/member/'], a[href*='/company/'], h2 a, h3 a")
            category_el = card.select_one(".category, .industry, .sector, [class*='category'], [class*='industry']")
            location_el = card.select_one(".location, .address, [class*='location'], [class*='address']")
            desc_el = card.select_one("p, .description, .summary, [class*='desc']")

            company_name = name_el.get_text(strip=True) if name_el else ""
            if not company_name or len(company_name) < 2:
                return None

            category = category_el.get_text(strip=True) if category_el else keyword
            mapped_sector = _map_sector(category) if category else sector
            location = location_el.get_text(strip=True) if location_el else "Dubai, UAE"
            description = desc_el.get_text(strip=True) if desc_el else f"{company_name} — {category}"

            profile_url = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                profile_url = href if href.startswith("http") else urljoin(BASE_URL, href)

            techs = _TECH_PATTERN.findall(f"{category} {description}")

            return RawLead(
                company_name=company_name,
                source=self.name,
                source_url=profile_url or DIRECTORY_URL,
                sector=mapped_sector,
                job_title="",
                job_url="",
                location=location if "UAE" in location or "Dubai" in location else f"{location}, Dubai, UAE",
                description=description[:500],
                technologies=list(set(techs)),
                raw_data={"keyword": keyword, "platform": "dubai_chamber", "category": category},
            )
        except Exception as exc:
            logger.debug(f"[DubaiChamber] parse error: {exc}")
            return None
