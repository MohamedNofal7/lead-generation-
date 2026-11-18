"""
Abu Dhabi Chamber of Commerce Business Directory scraper.
https://www.abudhabichamber.ae/
Scrapes the member business directory for UAE company leads.
"""
import re
from urllib.parse import urljoin
from loguru import logger
from scrapers.base_scraper import BaseScraper, RawLead

BASE_URL = "https://www.abudhabichamber.ae"

# Abu Dhabi Chamber may expose the directory at one of several paths —
# we try each in order until one yields results.
DIRECTORY_PATHS = [
    "/members-directory",
    "/membership/member-directory",
    "/business-directory",
    "/our-members",
    "/find-a-member",
]

CATEGORY_SECTOR_MAP = {
    "information technology": "saas",
    "software": "saas",
    "technology": "saas",
    "it services": "saas",
    "computer": "saas",
    "telecom": "saas",
    "digital": "saas",
    "financial": "fintech",
    "banking": "fintech",
    "insurance": "fintech",
    "investment": "fintech",
    "payment": "fintech",
    "healthcare": "healthtech",
    "medical": "healthtech",
    "pharma": "healthtech",
    "e-commerce": "ecommerce",
    "retail": "ecommerce",
    "trading": "ecommerce",
    "logistics": "logistics",
    "transport": "logistics",
    "shipping": "logistics",
    "freight": "logistics",
    "real estate": "real_estate_tech",
    "property": "real_estate_tech",
    "education": "edtech",
    "training": "edtech",
    "security": "cybersecurity",
}

_TECH_PATTERN = re.compile(
    r"\b(AWS|Azure|GCP|Kubernetes|Docker|React|Node\.js|Python|Java|SAP|Oracle|"
    r"Salesforce|ERP|CRM|Cloud|SaaS|AI|Blockchain|IoT)\b",
    re.IGNORECASE,
)


def _map_sector(category: str) -> str:
    cat_lower = category.lower()
    for key, sector in CATEGORY_SECTOR_MAP.items():
        if key in cat_lower:
            return sector
    return "saas"


class AbuDhabiChamberScraper(BaseScraper):
    """Scrapes Abu Dhabi Chamber of Commerce member directory."""

    name = "abudhabi_chamber"
    base_url = BASE_URL

    def __init__(self):
        super().__init__()
        self._active_directory_url: str | None = None

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawLead]:
        directory_url = self._resolve_directory_url()
        if not directory_url:
            logger.warning("[ADChamber] Could not find directory URL — skipping.")
            return []

        leads: list[RawLead] = []
        seen: set[str] = set()

        for keyword in keywords:
            try:
                batch = self._scrape_keyword(directory_url, sector, keyword, max_results - len(leads), seen)
                leads.extend(batch)
                if len(leads) >= max_results:
                    break
            except Exception as exc:
                logger.warning(f"[ADChamber] keyword={keyword!r} error: {exc}")
            self._sleep(2.0, 4.0)

        return leads[:max_results]

    def _resolve_directory_url(self) -> str | None:
        if self._active_directory_url:
            return self._active_directory_url

        for path in DIRECTORY_PATHS:
            url = f"{BASE_URL}{path}"
            try:
                resp = self._get(url)
                soup = self._parse_html(resp.text)
                # Confirm it looks like a directory page
                has_cards = bool(
                    soup.select("div[class*='member'], div[class*='company'], div[class*='business'], li[class*='member']")
                )
                has_search = bool(soup.select("input[type='search'], input[name='keyword'], input[name='q']"))
                if has_cards or has_search:
                    self._active_directory_url = url
                    logger.info(f"[ADChamber] Directory found at {url}")
                    return url
            except Exception:
                continue
            self._sleep(1.5, 3.0)

        # Return the most likely URL even if we couldn't verify
        logger.debug("[ADChamber] Falling back to default directory path")
        return f"{BASE_URL}{DIRECTORY_PATHS[0]}"

    def _scrape_keyword(self, directory_url: str, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        results = []
        page = 1

        while len(results) < limit and page <= 10:
            params = {"keyword": keyword, "search": keyword, "page": page, "p": page}
            try:
                resp = self._get(directory_url, params=params)
                soup = self._parse_html(resp.text)

                cards = (
                    soup.select("div.member-item, div.member-card, div.company-card")
                    or soup.select("article[class*='member'], article[class*='company']")
                    or soup.select("li[class*='member'], li[class*='company']")
                    or soup.select("div[class*='member'], div[class*='company']")
                )

                if not cards:
                    break

                for card in cards:
                    lead = self._parse_card(card, sector, keyword)
                    if lead and lead.company_name not in seen:
                        seen.add(lead.company_name)
                        results.append(lead)

                next_btn = soup.select_one("a.next, a[rel='next'], .pagination .next a, li.next a")
                if not next_btn:
                    break

                page += 1
                self._sleep(2.0, 4.0)
            except Exception as exc:
                logger.debug(f"[ADChamber] page {page} error: {exc}")
                break

        return results

    def _parse_card(self, card, sector: str, keyword: str) -> RawLead | None:
        try:
            name_el = card.select_one("h2, h3, h4, .name, .title, [class*='name'], [class*='title']")
            link_el = card.select_one("a[href*='/member'], a[href*='/company'], a[href*='/business'], h2 a, h3 a")
            category_el = card.select_one(".category, .industry, .sector, [class*='category']")
            location_el = card.select_one(".location, .address, .emirate, [class*='location']")
            desc_el = card.select_one("p.description, p.summary, .desc, [class*='desc']")

            company_name = name_el.get_text(strip=True) if name_el else ""
            if not company_name or len(company_name) < 2:
                return None

            category = category_el.get_text(strip=True) if category_el else keyword
            mapped_sector = _map_sector(category) if category else sector
            location = location_el.get_text(strip=True) if location_el else "Abu Dhabi, UAE"
            description = desc_el.get_text(strip=True) if desc_el else f"{company_name} — {category}"

            profile_url = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                profile_url = href if href.startswith("http") else urljoin(BASE_URL, href)

            techs = _TECH_PATTERN.findall(f"{category} {description}")

            return RawLead(
                company_name=company_name,
                source=self.name,
                source_url=profile_url or f"{BASE_URL}/members-directory",
                sector=mapped_sector,
                job_title="",
                job_url="",
                location=location if "UAE" in location or "Abu Dhabi" in location else f"{location}, Abu Dhabi, UAE",
                description=description[:500],
                technologies=list(set(techs)),
                raw_data={"keyword": keyword, "platform": "abudhabi_chamber", "category": category},
            )
        except Exception as exc:
            logger.debug(f"[ADChamber] parse error: {exc}")
            return None
