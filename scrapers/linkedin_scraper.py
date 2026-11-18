"""
LinkedIn company scraper — searches LinkedIn public company pages for companies
matching our ICP sectors. Does NOT scrape job postings; targets company profiles
so we can identify prospects hiring engineering talent.
"""
import re
from urllib.parse import quote
from loguru import logger
from scrapers.base_scraper import BaseScraper, RawLead
from config.sectors import TARGET_SECTORS


_TECH_PATTERN = re.compile(
    r"\b(AWS|Azure|GCP|Kubernetes|Docker|React|Angular|Node\.js|Python|Java|"
    r"Go|TypeScript|PostgreSQL|MongoDB|Redis|Kafka|Terraform|Microservices)\b",
    re.IGNORECASE,
)


class LinkedInScraper(BaseScraper):
    """
    Scrapes LinkedIn public company search results.
    Looks for companies in target sectors to identify prospects — not job postings.
    Note: LinkedIn heavily rate-limits unauthenticated requests; Apollo/Lusha are preferred.
    """

    name = "linkedin"
    base_url = "https://www.linkedin.com"

    def scrape(self, sector: str, keywords: list[str], max_results: int = 100) -> list[RawLead]:
        leads: list[RawLead] = []
        seen: set[str] = set()

        for keyword in keywords:
            try:
                results = self._scrape_companies(sector, keyword, max_results - len(leads), seen)
                leads.extend(results)
                if len(leads) >= max_results:
                    break
            except Exception as exc:
                logger.warning(f"[LinkedIn] keyword={keyword!r} error: {exc}")

        return leads[:max_results]

    def _scrape_companies(self, sector: str, keyword: str, limit: int, seen: set) -> list[RawLead]:
        results = []
        start = 0

        while len(results) < limit:
            url = f"{self.base_url}/search/results/companies/"
            params = {
                "keywords": keyword,
                "origin": "SWITCH_SEARCH_VERTICAL",
                "start": start,
            }
            try:
                resp = self._get(url, params=params)
                soup = self._parse_html(resp.text)

                cards = soup.select(
                    "div.entity-result__item, li.reusable-search__result-container"
                )
                if not cards:
                    break

                for card in cards:
                    lead = self._parse_company_card(card, sector, keyword)
                    if lead and lead.company_name not in seen:
                        seen.add(lead.company_name)
                        results.append(lead)

                start += 10
                self._sleep(3.0, 6.0)
            except Exception as exc:
                logger.debug(f"[LinkedIn] company search error start={start}: {exc}")
                break

        return results

    def _parse_company_card(self, card, sector: str, keyword: str) -> RawLead | None:
        try:
            name_el = card.select_one(
                "span.entity-result__title-text a span[aria-hidden='true'], "
                ".app-aware-link span[aria-hidden='true']"
            )
            link_el = card.select_one(
                "a.app-aware-link, a.entity-result__title-text"
            )
            subtitle_el = card.select_one(
                "div.entity-result__primary-subtitle, .entity-result__secondary-subtitle"
            )
            summary_el = card.select_one(
                "p.entity-result__summary"
            )

            company_name = name_el.get_text(strip=True) if name_el else ""
            if not company_name:
                return None

            subtitle = subtitle_el.get_text(strip=True) if subtitle_el else ""
            summary = summary_el.get_text(strip=True) if summary_el else ""
            profile_url = link_el.get("href", "").split("?")[0] if link_el else ""

            techs = _TECH_PATTERN.findall(f"{subtitle} {summary}")

            return RawLead(
                company_name=company_name,
                source=self.name,
                source_url=profile_url or f"{self.base_url}/search/results/companies/?keywords={quote(keyword)}",
                sector=sector,
                job_title="",
                job_url="",
                location=subtitle,
                description=summary,
                technologies=list(set(techs)),
                raw_data={"keyword": keyword, "platform": "linkedin_companies"},
            )
        except Exception as exc:
            logger.debug(f"[LinkedIn] company parse error: {exc}")
            return None
