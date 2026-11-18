"""
Lusha scraper — uses the Lusha Prospecting API to find companies and contacts.
Searches by industry keywords, seniority, and company size matching our ICP.
"""
import re
from loguru import logger
from scrapers.base_scraper import BaseScraper, RawLead
from config.settings import settings
from config.sectors import TARGET_SECTORS, ICP_CRITERIA


_TECH_PATTERN = re.compile(
    r"\b(AWS|Azure|GCP|Kubernetes|Docker|React|Angular|Node\.js|Python|Java|"
    r"Go|TypeScript|PostgreSQL|MongoDB|Redis|Kafka|Terraform|Microservices)\b",
    re.IGNORECASE,
)

LUSHA_BASE = "https://api.lusha.com"

_SENIORITY_MAP = {
    "CTO": ["c_suite"],
    "VP Engineering": ["vp"],
    "VP of Engineering": ["vp"],
    "Director of Engineering": ["director"],
    "Director of IT": ["director"],
    "Head of Technology": ["director", "vp"],
    "Engineering Manager": ["manager"],
    "Chief Information Officer": ["c_suite"],
    "CISO": ["c_suite"],
    "Chief Digital Officer": ["c_suite"],
    "Head of IT": ["director"],
    "Head of Product": ["director", "vp"],
}


def _titles_to_seniority(titles: list[str]) -> list[str]:
    levels = set()
    for t in titles:
        levels.update(_SENIORITY_MAP.get(t, ["director"]))
    return list(levels) or ["c_suite", "vp", "director"]


class LushaScraper(BaseScraper):
    """Finds company leads and contacts via the Lusha Prospecting API."""

    name = "lusha"
    base_url = LUSHA_BASE

    def __init__(self):
        super().__init__()
        self._api_key = settings.lusha_api_key
        if not self._api_key:
            logger.warning("[Lusha] No LUSHA_API_KEY configured — Lusha scraper will be skipped.")

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawLead]:
        if not self._api_key:
            return []

        sector_cfg = TARGET_SECTORS.get(sector, {})
        titles = sector_cfg.get("titles", ["CTO", "VP Engineering", "Director of Engineering"])
        seniority_levels = _titles_to_seniority(titles)
        size_ranges = self._icp_size_ranges(sector_cfg.get("company_size", ["51-200", "201-500"]))

        leads: list[RawLead] = []
        seen: set[str] = set()

        for keyword in keywords:
            try:
                batch = self._search_contacts(
                    sector, keyword, seniority_levels, size_ranges, max_results - len(leads), seen
                )
                leads.extend(batch)
                if len(leads) >= max_results:
                    break
            except Exception as exc:
                logger.warning(f"[Lusha] keyword={keyword!r} error: {exc}")
            self._sleep(1.0, 2.5)

        return leads[:max_results]

    def _icp_size_ranges(self, size_labels: list[str]) -> list[dict]:
        mapping = {
            "1-10": {"min": 1, "max": 10},
            "11-50": {"min": 11, "max": 50},
            "51-200": {"min": 51, "max": 200},
            "201-500": {"min": 201, "max": 500},
            "501-1000": {"min": 501, "max": 1000},
            "1001-5000": {"min": 1001, "max": 5000},
        }
        return [mapping[s] for s in size_labels if s in mapping]

    def _search_contacts(
        self,
        sector: str,
        keyword: str,
        seniority: list[str],
        size_ranges: list[dict],
        limit: int,
        seen: set[str],
    ) -> list[RawLead]:
        results = []
        page = 1

        while len(results) < limit and page <= 5:
            payload = {
                "filters": {
                    "jobTitle": {"include": [keyword]},
                    "seniority": {"include": seniority},
                    "companySize": size_ranges,
                    "industry": {"include": [keyword]},
                },
                "pagination": {
                    "page": page,
                    "pageSize": min(25, limit - len(results)),
                },
            }

            try:
                resp = self._client.post(
                    f"{LUSHA_BASE}/prospecting/search",
                    json=payload,
                    headers={
                        "api_key": self._api_key,
                        "Content-Type": "application/json",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                logger.debug(f"[Lusha] contacts page {page} failed: {exc}")
                break

            contacts = data.get("data", {}).get("items", [])
            if not contacts:
                break

            for contact in contacts:
                company = contact.get("company", {})
                company_name = company.get("name", "")
                if not company_name or company_name in seen:
                    continue

                seen.add(company_name)
                results.append(self._build_lead(contact, company, sector, keyword))

            total = data.get("data", {}).get("totalItems", 0)
            if page * 25 >= total:
                break

            page += 1
            self._sleep(1.0, 2.0)

        return results

    def _build_lead(self, contact: dict, company: dict, sector: str, keyword: str) -> RawLead:
        company_name = company.get("name", "Unknown")
        job_title = contact.get("jobTitle", "")
        location_parts = filter(None, [
            company.get("city", ""),
            company.get("state", ""),
            company.get("country", ""),
        ])
        location = ", ".join(location_parts)
        website = company.get("website", "")
        employee_count = str(company.get("employeeCount", ""))
        industry = company.get("industry", sector)

        techs = _TECH_PATTERN.findall(industry)

        description = (
            f"Contact: {contact.get('firstName', '')} {contact.get('lastName', '')} ({job_title}). "
            f"Company: {company_name}. Industry: {industry}. "
            f"Employees: {employee_count}. Website: {website}"
        )

        return RawLead(
            company_name=company_name,
            source=self.name,
            source_url=website or f"https://www.lusha.com/company-search/?q={keyword}",
            sector=sector,
            job_title=job_title,
            job_url="",
            location=location,
            description=description,
            technologies=list(set(techs)),
            raw_data={
                "keyword": keyword,
                "platform": "lusha",
                "contact_name": f"{contact.get('firstName', '')} {contact.get('lastName', '')}".strip(),
                "contact_email": contact.get("email", ""),
                "contact_linkedin": contact.get("linkedInUrl", ""),
                "company_domain": company.get("domain", ""),
                "lusha_id": contact.get("id", ""),
            },
        )
