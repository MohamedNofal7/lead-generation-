"""
Apollo.io scraper — uses the Apollo REST API to find companies and decision-maker contacts.
Searches by sector keywords and employee size range, then fetches matching contacts.
"""
import re
from loguru import logger
from scrapers.base_scraper import BaseScraper, RawLead
from config.settings import settings
from config.sectors import TARGET_SECTORS, ICP_CRITERIA


_TECH_PATTERN = re.compile(
    r"\b(AWS|Azure|GCP|Kubernetes|Docker|React|Angular|Node\.js|Python|Java|"
    r"Go|TypeScript|PostgreSQL|MongoDB|Redis|Kafka|Terraform|Microservices|"
    r"Salesforce|HubSpot|SAP|Oracle|Snowflake|Databricks)\b",
    re.IGNORECASE,
)

APOLLO_BASE = "https://api.apollo.io/v1"

_SIZE_RANGES = {
    "1-10": "1,10",
    "11-50": "11,50",
    "51-200": "51,200",
    "201-500": "201,500",
    "501-1000": "501,1000",
    "1001-5000": "1001,5000",
    "5001-10000": "5001,10000",
}


class ApolloScraper(BaseScraper):
    """Finds company leads via Apollo.io people and company search APIs."""

    name = "apollo"
    base_url = APOLLO_BASE

    def __init__(self):
        super().__init__()
        self._api_key = settings.apollo_api_key
        if not self._api_key:
            logger.warning("[Apollo] No APOLLO_API_KEY configured — Apollo scraper will be skipped.")

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawLead]:
        if not self._api_key:
            return []

        sector_cfg = TARGET_SECTORS.get(sector, {})
        icp_sizes = sector_cfg.get("company_size", ICP_CRITERIA.get("company_size_ranges", ["51,200", "201,500"]))
        target_titles = sector_cfg.get("titles", ["CTO", "VP Engineering", "Director of Engineering"])

        size_ranges = [_SIZE_RANGES[s] for s in icp_sizes if s in _SIZE_RANGES]

        leads: list[RawLead] = []
        seen: set[str] = set()

        for keyword in keywords:
            try:
                batch = self._search_people(sector, keyword, target_titles, size_ranges, max_results - len(leads), seen)
                leads.extend(batch)
                if len(leads) >= max_results:
                    break
            except Exception as exc:
                logger.warning(f"[Apollo] keyword={keyword!r} error: {exc}")
            self._sleep(1.0, 2.5)

        return leads[:max_results]

    def _search_people(
        self,
        sector: str,
        keyword: str,
        titles: list[str],
        size_ranges: list[str],
        limit: int,
        seen: set[str],
    ) -> list[RawLead]:
        results = []
        page = 1

        while len(results) < limit and page <= 5:
            payload = {
                "api_key": self._api_key,
                "page": page,
                "per_page": min(25, limit - len(results)),
                "person_titles": titles,
                "q_keywords": keyword,
                "organization_num_employees_ranges": size_ranges,
            }

            try:
                resp = self._client.post(
                    f"{APOLLO_BASE}/mixed_people/search",
                    json=payload,
                    headers={"Content-Type": "application/json", "Cache-Control": "no-cache"},
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                logger.debug(f"[Apollo] people search page {page} failed: {exc}")
                break

            people = data.get("people", [])
            if not people:
                break

            for person in people:
                org = person.get("organization") or {}
                company_name = org.get("name") or person.get("organization_name", "")
                if not company_name or company_name in seen:
                    continue

                seen.add(company_name)
                results.append(self._build_lead(person, org, sector, keyword))

            pagination = data.get("pagination", {})
            if page >= pagination.get("total_pages", 1):
                break

            page += 1
            self._sleep(1.0, 2.0)

        return results

    def _build_lead(self, person: dict, org: dict, sector: str, keyword: str) -> RawLead:
        company_name = org.get("name") or person.get("organization_name", "Unknown")
        job_title = person.get("title", "")
        location = (
            org.get("raw_address")
            or f"{org.get('city', '')}, {org.get('country', '')}".strip(", ")
        )
        website = org.get("website_url", "")
        employee_count = str(org.get("estimated_num_employees", ""))
        industries = ", ".join(org.get("industry_tag_hash", {}).keys()) if org.get("industry_tag_hash") else sector

        tech_stack = org.get("technology_names", []) or []
        pattern_matches = _TECH_PATTERN.findall(f"{industries} {' '.join(tech_stack)}")
        all_techs = list(set(tech_stack[:10] + pattern_matches))

        description = (
            f"Contact: {person.get('name', '')} ({job_title}). "
            f"Company: {company_name}. Industry: {industries}. "
            f"Employees: {employee_count}. Website: {website}"
        )

        return RawLead(
            company_name=company_name,
            source=self.name,
            source_url=website or f"https://app.apollo.io/#/people?q_keywords={keyword}",
            sector=sector,
            job_title=job_title,
            job_url="",
            location=location,
            description=description,
            technologies=all_techs,
            raw_data={
                "keyword": keyword,
                "platform": "apollo",
                "contact_name": person.get("name", ""),
                "contact_email": person.get("email", ""),
                "contact_linkedin": person.get("linkedin_url", ""),
                "company_domain": org.get("primary_domain", ""),
                "apollo_id": person.get("id", ""),
            },
        )
