"""
Scraper Agent — orchestrates UAE directory scrapers using Claude for planning.

Target sectors : Aquaculture, Agriculture, Manufacturing, Food, Real Estate
Target country : UAE only
Sources        : Yellow Pages AE, Zawya, Gulfood
Output         : rows written to the `companies` DB table
                 (name, website, city, sector, employee_range, country="UAE")

Imports scrapers directly by filename so scrapers/__init__.py is not affected.
"""
import uuid
from datetime import datetime
from urllib.parse import urlparse

import anthropic
from loguru import logger

from config.settings import settings
from database.db import get_db
from database.models import Company, ScrapeRun
from scrapers.base_scraper import RawCompany
from scrapers.yellowpages_ae import YellowPagesAEScraper
from scrapers.zawya import ZawyaScraper
from scrapers.gulfood import GulfoodScraper
from scrapers.gulfood_manufacturing import GulfoodManufacturingScraper


# ---- Target configuration -----------------------------------------------

UAE_SECTORS = {
    "aquaculture": {
        "keywords": ["aquaculture UAE", "fish farming UAE", "fisheries UAE", "seafood UAE", "marine farming UAE"],
    },
    "agriculture": {
        "keywords": ["agriculture UAE", "farming UAE", "agribusiness UAE", "horticulture UAE", "crop production UAE"],
    },
    "manufacturing": {
        "keywords": ["manufacturing UAE", "industrial UAE", "factory UAE", "fabrication Dubai", "production UAE"],
    },
    "food": {
        "keywords": ["food processing UAE", "food manufacturing UAE", "food technology UAE", "FMCG UAE", "beverage UAE"],
    },
    "real_estate": {
        "keywords": ["real estate UAE", "property developer UAE", "construction UAE", "contracting Dubai", "proptech UAE"],
    },
}

UAE_SCRAPER_REGISTRY = {
    "yellowpages_ae": YellowPagesAEScraper,
    "zawya": ZawyaScraper,
    "gulfood": GulfoodScraper,
    "gulfood_manufacturing": GulfoodManufacturingScraper,
}

# Which sources are best suited per sector
_SECTOR_SOURCE_HINTS = {
    "food": ["gulfood_manufacturing", "gulfood", "yellowpages_ae", "zawya"],
    "aquaculture": ["gulfood", "zawya", "yellowpages_ae"],
    "agriculture": ["gulfood", "zawya", "yellowpages_ae"],
    "manufacturing": ["gulfood_manufacturing", "yellowpages_ae", "zawya"],
    "real_estate": ["yellowpages_ae", "zawya"],
}


# ---- Claude planning tool -----------------------------------------------

_SYSTEM_PROMPT = """You are a lead generation orchestration agent for Pioneers IT, an IT services company in the UAE.
Your task: plan which UAE-specific sources and keywords to use to find companies in target sectors.

Target sectors: aquaculture, agriculture, manufacturing, food, real_estate
Target country: UAE only
Available sources: yellowpages_ae, zawya, gulfood, gulfood_manufacturing

Source notes:
- yellowpages_ae: Yellow Pages UAE — broad coverage across all sectors, returns 200
- zawya: Reuters MENA business intelligence — strong for all sectors, returns 200
- gulfood: Gulfood trade show exhibitors — best for food/aquaculture/agriculture, may return 301 (handled gracefully)
- gulfood_manufacturing: Gulfood Manufacturing 2025 POST API — UAE exhibitors only, best for manufacturing and food

Rules:
- Select 2-3 sectors per run (highest opportunity)
- For each sector pick 2-3 sources (prefer sector-relevant ones)
- Use UAE/GCC-specific keywords (e.g. "fish farm UAE" not just "fish farm")
- Keep max_results per sector between 50-150
Return ONLY valid JSON via the tool — no explanation."""

_PLANNING_TOOL = {
    "name": "create_scraping_plan",
    "description": "Create a UAE-focused scraping plan targeting specific sectors and sources",
    "input_schema": {
        "type": "object",
        "properties": {
            "sectors": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "sector": {"type": "string"},
                        "sources": {"type": "array", "items": {"type": "string"}},
                        "keywords": {"type": "array", "items": {"type": "string"}},
                        "max_results": {"type": "integer"},
                        "priority": {"type": "integer"},
                    },
                    "required": ["sector", "sources", "keywords", "max_results", "priority"],
                },
            },
            "reasoning": {"type": "string"},
        },
        "required": ["sectors", "reasoning"],
    },
}


# ---- Agent ---------------------------------------------------------------

class ScraperAgent:

    def __init__(self):
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    @staticmethod
    def _run_scraper(scraper_cls, sector: str, keywords: list, max_results: int) -> list:
        with scraper_cls() as scraper:
            return scraper.scrape(sector, keywords, max_results)

    def run(self, max_leads: int | None = None) -> dict:
        max_leads = max_leads or settings.max_leads_per_run
        run_id = str(uuid.uuid4())[:8]
        logger.info(f"[ScraperAgent] Run {run_id} starting (max={max_leads})")

        plan = self._create_plan()
        logger.info(f"[ScraperAgent] Plan: {plan.get('reasoning', '')[:120]}")

        all_companies: list[RawCompany] = []
        run_meta: dict = {"run_id": run_id, "plan": plan, "sources": {}}

        sectors_sorted = sorted(plan.get("sectors", []), key=lambda x: x.get("priority", 9))

        for sector_plan in sectors_sorted:
            if len(all_companies) >= max_leads:
                break

            sector = sector_plan["sector"]
            if sector not in UAE_SECTORS:
                logger.warning(f"[ScraperAgent] Unknown sector '{sector}' — skipping")
                continue

            sources = sector_plan.get("sources", _SECTOR_SOURCE_HINTS.get(sector, ["zawya"]))
            keywords = sector_plan.get("keywords", UAE_SECTORS[sector]["keywords"])
            per_source = sector_plan.get("max_results", 60) // max(len(sources), 1)

            for source_name in sources:
                if len(all_companies) >= max_leads:
                    break
                if source_name not in UAE_SCRAPER_REGISTRY:
                    logger.warning(f"[ScraperAgent] Unknown source '{source_name}' — skipping")
                    continue

                scraper_cls = UAE_SCRAPER_REGISTRY[source_name]
                try:
                    companies = self._run_scraper(scraper_cls, sector, keywords, per_source)
                    all_companies.extend(companies)
                    key = f"{sector}:{source_name}"
                    run_meta["sources"][key] = len(companies)
                    logger.info(f"[ScraperAgent] {source_name}/{sector}: {len(companies)} companies")
                except Exception as exc:
                    logger.error(f"[ScraperAgent] {source_name}/{sector} failed: {exc}")

        saved = self._save_companies(all_companies[:max_leads], run_id)
        logger.info(f"[ScraperAgent] Run {run_id} done — scraped={len(all_companies)}, saved={saved}")
        return {"run_id": run_id, "total_scraped": len(all_companies), "saved": saved, "meta": run_meta}

    # ---- planning --------------------------------------------------------

    def _create_plan(self) -> dict:
        available_sectors = list(UAE_SECTORS.keys())
        available_sources = list(UAE_SCRAPER_REGISTRY.keys())

        prompt = (
            f"Available sectors: {available_sectors}\n"
            f"Available sources: {available_sources} (yellowpages_ae=YellowPagesAE, zawya=Zawya, gulfood=Gulfood, gulfood_manufacturing=GulfoodMfg2025API)\n"
            f"Current date: {datetime.utcnow().strftime('%Y-%m-%d')}\n"
            f"Max companies target: {settings.max_leads_per_run}\n\n"
            "Create a scraping plan for the UAE market. "
            "Pick 2-3 sectors with the most opportunity for an IT services company."
        )

        try:
            response = self._client.messages.create(
                model=settings.claude_model,
                max_tokens=1024,
                system=_SYSTEM_PROMPT,
                tools=[_PLANNING_TOOL],
                tool_choice={"type": "tool", "name": "create_scraping_plan"},
                messages=[{"role": "user", "content": prompt}],
            )
            for block in response.content:
                if block.type == "tool_use" and block.name == "create_scraping_plan":
                    return block.input
        except Exception as exc:
            logger.warning(f"[ScraperAgent] Planning failed, using defaults: {exc}")

        return self._default_plan()

    def _default_plan(self) -> dict:
        return {
            "sectors": [
                {
                    "sector": "food",
                    "sources": ["gulfood_manufacturing", "gulfood", "yellowpages_ae", "zawya"],
                    "keywords": ["food processing UAE", "food manufacturing UAE", "FMCG UAE", "food technology UAE"],
                    "max_results": 80,
                    "priority": 1,
                },
                {
                    "sector": "manufacturing",
                    "sources": ["gulfood_manufacturing", "yellowpages_ae", "zawya"],
                    "keywords": ["manufacturing UAE", "industrial UAE", "factory UAE", "fabrication Dubai"],
                    "max_results": 70,
                    "priority": 2,
                },
                {
                    "sector": "real_estate",
                    "sources": ["yellowpages_ae", "zawya"],
                    "keywords": ["real estate developer UAE", "construction company UAE", "contracting Dubai"],
                    "max_results": 50,
                    "priority": 3,
                },
            ],
            "reasoning": (
                "Default plan: food + manufacturing via Gulfood Manufacturing API + Gulfood + Yellow Pages AE + Zawya, "
                "real_estate via Yellow Pages AE + Zawya. UAE-only."
            ),
        }

    # ---- persistence -----------------------------------------------------

    def _save_companies(self, raw_companies: list[RawCompany], run_id: str) -> int:
        saved = 0
        with get_db() as db:
            scrape_run = ScrapeRun(
                run_id=run_id,
                source="uae_directories",
                status="completed",
                leads_found=len(raw_companies),
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
            )
            db.add(scrape_run)

            for raw in raw_companies:
                if not raw.name or len(raw.name) < 2:
                    continue

                # Deduplicate by name (case-insensitive)
                existing = (
                    db.query(Company)
                    .filter(Company.name.ilike(raw.name))
                    .first()
                )
                if existing:
                    continue

                # Deduplicate by domain if we have one
                domain = raw.domain
                if domain:
                    existing_domain = db.query(Company).filter(Company.domain == domain).first()
                    if existing_domain:
                        continue

                company = Company(
                    name=raw.name,
                    website=raw.website or None,
                    domain=domain or None,
                    city=raw.city or None,
                    country="UAE",
                    sector=raw.sector or None,
                    employee_range=raw.employee_range or None,
                    raw_data=raw.raw_data,
                )
                db.add(company)
                saved += 1

            scrape_run.leads_found = saved

        return saved
