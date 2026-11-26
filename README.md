# Pioneers IT Lead Generation Platform

This repository contains a working prototype for discovering UAE target companies, enriching company and contact records, detecting buying signals, scoring leads, drafting sales personalisation, and supporting a human-operated outreach workflow.

> **Handover note:** This is a prototype, not an enterprise-ready platform. The detailed current-state architecture, data flow, file map, reusable capabilities, gaps, and phased rebuild recommendation are in [docs/SYSTEM_DESIGN_HANDOVER.md](docs/SYSTEM_DESIGN_HANDOVER.md). The business handover and operating context are in [HANDOVER.md](HANDOVER.md).

## Current pipeline

```text
UAE directories and trade-show sources
    -> ScraperAgent -> company records
    -> EnrichmentAgent -> Apollo company/contact data, signal scoring, lead records
    -> ResearchAgent -> AI-generated contact personalisation
    -> Flask dashboard, exports, and sales review

Google News signal scan -> prospect signals (a separate CLI workflow)
LinkedInAgent -> draft/queue -> Excel send list -> human sends and records outcomes
```

The scheduled full pipeline runs scrape, enrich, and research. Signal scans and LinkedIn operations are separate commands. Email campaigns and replies currently live outside this application.

## Main folders

| Path | Purpose |
|---|---|
| `agents/` | Pipeline orchestration, signal scanning, research, and LinkedIn workflow |
| `scrapers/` | External company/source connectors and common scraper types |
| `enrichment/` | Apollo integration, credit controls, and buying-signal scoring |
| `database/` | SQLAlchemy models, database engine/session setup, and dashboard users |
| `dashboard/` | Flask routes, authentication, templates, CSS, and static assets |
| `config/` | Runtime settings, sector/ICP definitions, and signal playbooks |
| `scheduler/`, `reports/` | Scheduled jobs and weekly reporting |
| `docs/`, `migrations/` | Schema reference, build specs, and SQL migrations |
| `tests/` | Pytest tests for models, scrapers, dashboard, Apollo client, and signals |

## Run locally

```powershell
pip install -r requirements.txt
Copy-Item .env.example .env
# Add approved credentials to .env
python main.py init
python main.py dashboard
```

Open `http://localhost:5000`. Create a dashboard user with `python create_user.py`.

Useful commands:

| Command | Purpose |
|---|---|
| `python main.py run` | Run scrape, enrich, and research in sequence |
| `python main.py scrape` | Run company discovery |
| `python main.py enrich` | Enrich and qualify leads; may consume Apollo credits |
| `python main.py research` | Generate contact personalisation |
| `python main.py signals --sector <sector>` | Run the separate Google News signal scan |
| `python main.py linkedin daily-status` | View LinkedIn outreach queue and activity |
| `python main.py schedule` | Start recurring pipeline and weekly report jobs |
| `python main.py status` | Show lead counts and average score |

## Important handling notes

- Never commit `.env`, API credentials, the SQLite databases, or prospect/contact exports.
- Enrichment can spend paid provider credits. Confirm the account, credit budget, and intended batch before running it.
- LinkedIn activity is designed for human sending; do not add unapproved browser automation.
- The current deployment and data-sync arrangement are not a recommended enterprise target. See the system-design handover before extending or rebuilding the platform.
