from dataclasses import dataclass, field
from typing import Optional
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential
from loguru import logger

from config.settings import settings


@dataclass
class EnrichedCompany:
    name: str
    domain: str = ""
    industry: str = ""
    employee_count: int = 0
    employee_range: str = ""
    headquarters: str = ""
    country: str = ""
    city: str = ""
    description: str = ""
    technologies: list = field(default_factory=list)
    funding_stage: str = ""
    total_funding: str = ""
    founded_year: int = 0
    linkedin_url: str = ""
    website: str = ""
    apollo_id: str = ""
    raw_data: dict = field(default_factory=dict)


@dataclass
class EnrichedContact:
    first_name: str = ""
    last_name: str = ""
    full_name: str = ""
    title: str = ""
    email: str = ""
    email_verified: bool = False
    phone: str = ""
    linkedin_url: str = ""
    seniority: str = ""
    department: str = ""
    apollo_id: str = ""
    raw_data: dict = field(default_factory=dict)


class ApolloClient:
    BASE_URL = "https://api.apollo.io/api/v1"

    def __init__(self, api_key: str = ""):
        self._api_key = api_key or settings.apollo_api_key
        self._client = httpx.Client(
            base_url=self.BASE_URL,
            timeout=30.0,
            headers={
                "Content-Type": "application/json",
                "Cache-Control": "no-cache",
                "X-Api-Key": self._api_key,
            },
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=8))
    def _post(self, path: str, payload: dict) -> dict:
        resp = self._client.post(path, json=payload)
        if resp.status_code == 429:
            raise httpx.HTTPStatusError("Rate limited", request=resp.request, response=resp)
        resp.raise_for_status()
        return resp.json()

    def enrich_company(self, domain: str = "", name: str = "") -> Optional[EnrichedCompany]:
        if not domain and not name:
            return None
        try:
            payload: dict = {"per_page": 1, "page": 1}
            if domain:
                payload["organization_domains"] = [domain]
            if name:
                payload["q_organization_name"] = name
            data = self._post("/mixed_companies/search", payload)
            orgs = data.get("organizations", [])
            if not orgs:
                return None
            return self._parse_company(orgs[0])
        except Exception as exc:
            logger.warning(f"[Apollo] enrich_company domain={domain!r}: {exc}")
            return None

    def bulk_enrich_companies(self, domains: list[str]) -> list[EnrichedCompany]:
        if not domains:
            return []
        results = []
        for domain in domains[:10]:
            company = self.enrich_company(domain=domain)
            if company:
                results.append(company)
        return results

    DECISION_MAKER_TITLES = [
        "CFO", "Chief Financial Officer", "Finance Director", "Head of Finance",
        "Finance Manager", "Chief Accountant", "Financial Controller", "Auditor",
        "IT Director", "Head of IT", "ERP Manager", "IT Manager",
        "Digital Transformation Manager", "Technology Manager", "CTO", "CEO",
        "Managing Director", "COO", "Operations Manager", "General Manager",
        "Head of Operations", "Director of Operations", "Production Manager",
        "Farm Manager",
    ]

    def get_decision_makers(self, company_name: str, sector: str = "") -> list[EnrichedContact]:
        payload: dict = {
            "q_organization_name": company_name,
            "contact_titles": self.DECISION_MAKER_TITLES,
            "per_page": 10,
        }
        try:
            data = self._post("/contacts/search", payload)
            people = data.get("contacts", [])
            return [self._parse_contact(p) for p in people]
        except Exception as exc:
            logger.warning(f"[Apollo] get_decision_makers company={company_name!r}: {exc}")
            return []

    def _parse_company(self, org: dict) -> EnrichedCompany:
        techs = [t.get("name", "") for t in org.get("current_technologies", []) if t.get("name")]
        return EnrichedCompany(
            name=org.get("name", ""),
            domain=org.get("primary_domain", ""),
            industry=org.get("industry", ""),
            employee_count=org.get("estimated_num_employees", 0) or 0,
            employee_range=self._employee_range(org.get("estimated_num_employees", 0)),
            headquarters=org.get("raw_address", ""),
            country=org.get("country", ""),
            city=org.get("city", ""),
            description=org.get("short_description", ""),
            technologies=techs,
            funding_stage=org.get("latest_funding_stage", ""),
            total_funding=str(org.get("total_funding", "") or ""),
            founded_year=org.get("founded_year", 0) or 0,
            linkedin_url=org.get("linkedin_url", ""),
            website=org.get("website_url", ""),
            apollo_id=org.get("id", ""),
            raw_data=org,
        )

    def _parse_contact(self, person: dict) -> EnrichedContact:
        return EnrichedContact(
            first_name=person.get("first_name", ""),
            last_name=person.get("last_name", ""),
            full_name=person.get("name", ""),
            title=person.get("title", ""),
            email=person.get("email", ""),
            email_verified=person.get("email_status", "") == "verified",
            phone="",
            linkedin_url=person.get("linkedin_url", ""),
            seniority=person.get("seniority", ""),
            department=person.get("departments", [""])[0] if person.get("departments") else "",
            apollo_id=person.get("id", ""),
            raw_data=person,
        )

    @staticmethod
    def _employee_range(count: int) -> str:
        if not count:
            return ""
        if count <= 10:
            return "1-10"
        if count <= 50:
            return "11-50"
        if count <= 200:
            return "51-200"
        if count <= 500:
            return "201-500"
        if count <= 1000:
            return "501-1000"
        if count <= 5000:
            return "1001-5000"
        return "5001+"

    def close(self):
        self._client.close()
