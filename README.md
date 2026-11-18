# Pioneers IT — Lead Generation Pipeline

AI-powered B2B lead generation system that scrapes job boards, enriches company data via Apollo.io, detects buying signals, and surfaces qualified leads for Pioneers IT's sales team.

## Architecture

```
main.py                    # CLI entry point
├── agents/
│   ├── scraper_agent.py   # Claude-orchestrated multi-source scraping
│   ├── enrichment_agent.py # Apollo enrichment + signal detection + scoring
│   └── research_agent.py  # Deep-dive briefs + outreach email generation
├── scrapers/
│   ├── indeed_scraper.py
│   ├── linkedin_scraper.py
│   └── glassdoor_scraper.py
├── enrichment/
│   ├── apollo_client.py   # Apollo.io REST API wrapper
│   └── signal_detector.py # Buying signal detection & ICP scoring
├── database/
│   ├── models.py          # SQLAlchemy models
│   └── db.py              # Engine + session management
├── scheduler/
│   └── pipeline_scheduler.py  # APScheduler cron jobs
├── dashboard/
│   ├── app.py             # Flask dashboard
│   └── templates/         # Jinja2 HTML templates
├── reports/
│   └── weekly_report.py   # HTML report + email delivery
└── config/
    ├── settings.py        # Pydantic settings
    └── sectors.py         # ICP criteria & target sectors
```

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env with your ANTHROPIC_API_KEY and APOLLO_API_KEY

# 3. Initialize database
python main.py init

# 4. Run full pipeline
python main.py run

# 5. Launch dashboard
python main.py dashboard
# Open http://localhost:5000
```

## CLI Commands

| Command | Description |
|---------|-------------|
| `python main.py init` | Initialize database |
| `python main.py run` | Full pipeline: scrape → enrich → research |
| `python main.py scrape` | Scraping phase only |
| `python main.py enrich` | Enrichment phase only |
| `python main.py research` | Brief generation only |
| `python main.py dashboard` | Start web dashboard |
| `python main.py schedule` | Start background scheduler |
| `python main.py report` | Generate weekly HTML report |
| `python main.py status` | Show lead pipeline stats |

## Pipeline Flow

```
Job Boards (Indeed, LinkedIn, Glassdoor)
    ↓ ScraperAgent (Claude-planned)
Raw Leads (company name, job title, tech stack)
    ↓ EnrichmentAgent
Apollo.io enrichment (employees, funding, contacts, technologies)
    ↓ SignalDetector
Buying signals (hiring spree, funding, cloud adoption, growth stage)
    ↓ Claude qualification
ICP Score (0-100) → Qualified / Disqualified
    ↓ ResearchAgent
AI Sales Brief + Personalized Outreach Email
    ↓ Dashboard / Weekly Report
Sales Team
```

## Target Sectors

- **Fintech** — digital banking, payment solutions, insurtech
- **HealthTech** — digital health, telemedicine, EHR platforms
- **SaaS** — B2B software, Series A/B companies
- **E-commerce** — online retail, DTC brands
- **Logistics** — supply chain, last-mile delivery
- **EdTech** — e-learning, LMS platforms
- **Cybersecurity** — cloud security, compliance-driven companies

## ICP Criteria

- 50–5,000 employees
- Modern cloud tech stack (AWS, Azure, GCP, Kubernetes)
- Growth-stage funding (Series A–C)
- Active tech hiring
- US, UK, Canada, Australia, UAE

## Environment Variables

See `.env.example` for all required and optional settings.

Key variables:
- `ANTHROPIC_API_KEY` — required for all AI features
- `APOLLO_API_KEY` — required for enrichment
- `DATABASE_URL` — defaults to SQLite at `data/leadgen.db`
- `SCRAPE_INTERVAL_HOURS` — pipeline cadence (default: 24)

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```

## Dashboard Features

- Live lead counts by status and sector
- Searchable lead table with filters
- Lead detail page with company info, contacts, signals
- One-click AI brief and outreach email generation
- Trigger pipeline runs from UI
- Status update workflow

## Weekly Report

Auto-generated every Monday at 07:00 UTC (when scheduler is running).
HTML report includes: pipeline stats, top qualified leads, sector breakdown.
Delivered by email if SMTP is configured.
