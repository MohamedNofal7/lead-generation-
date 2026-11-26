# Claude Sales Platform: Handover for the AI Engineering Team

Prepared for the Pioneers IT AI engineering team, 18 November 2026.
Follows the analysis session of 17 November 2026.

## What this is

A working prototype of an AI sales platform for Pioneers IT. It finds UAE target companies, enriches decision makers through Apollo, uses Claude to research accounts and draft personalised outreach, and tracks LinkedIn and email outreach in a Flask dashboard. It was built and run by one operator to prove the concept.

For the full system architecture, data flow, file map, reusable parts, enterprise gaps, and phased rebuild recommendation, see [docs/SYSTEM_DESIGN_HANDOVER.md](docs/SYSTEM_DESIGN_HANDOVER.md). That document explicitly separates the current prototype from the proposed enterprise design.

## What is in this package

| Path | Contents |
|---|---|
| `agents/` | Scraper, Enrichment, Research, Signal and LinkedIn agents |
| `scrapers/` | Source scrapers (Gulfood, Zawya, chambers, trade shows, Apollo and others) |
| `enrichment/` | Apollo client, credit tracker, signal detection and signal engine |
| `config/` | Settings, sector and ICP definitions, signal playbooks |
| `database/` | SQLAlchemy models, engine (SQLite locally, Turso when its env vars are set), auth models |
| `dashboard/` | Flask app, login, templates, Pioneers IT styling |
| `migrations/` | SQL migration for the LinkedIn outreach table |
| `reports/`, `scheduler/` | Weekly report and scheduled pipeline runs |
| `tests/` | Unit tests (pytest) |
| `docs/schema.sql` | Current database schema, no data |
| `docs/LINKEDIN_BUILD_SPEC.md` | Build spec for the LinkedIn module |
| root `*.py` | CLI entry point (`main.py`), Turso migration and user creation, plus one off loading, checking and export scripts written during operation |
| root `*.xlsx`, `*.csv` | Working lists and exports used during operation |

## What is included and what is not

* **Included:** the full working folder, including the SQLite database (`data/leadgen.db`), Excel and CSV exports, logs, and every operational script.
* **Not included: secrets.** `.env` is not included and `.env.example` holds placeholders only. Use your own Anthropic, Apollo and Turso credentials.
* **Not included: original git history.** This is a fresh repository. The `.gitignore` keeps the database, Excel, CSV and `.env` files out of git, so they sit in the folder but are not committed. Keep it that way when you push to a shared repo.

## Architecture

* Python 3.12, SQLAlchemy, Click CLI
* Flask dashboard with login (Flask Login), deployed on Render free tier (`render.yaml`, service `pioneers-leadgen`, gunicorn)
* Database: SQLite locally at `data/leadgen.db`, mirrored to a Turso cloud database used by the Render deployment. Sync between the two is manual (`migrate_to_turso.py`, `patch_db_turso.py`)
* The deployed dashboard is read only and holds no Apollo or Anthropic keys by design. Anything that spends credits runs from the local CLI
* Apollo.io for company and contact enrichment, Claude (Anthropic API) for research, briefs and message drafting

Pipeline: Scraper, then Enrichment (Apollo plus signal detection and scoring), then Research (Claude briefs and personalisation), then LinkedIn Outreach (compose, queue, export daily send list, track replies). Email outreach currently runs in Apollo sequences outside this codebase.

## Run locally

```
pip install -r requirements.txt
cp .env.example .env        # fill in your own keys
python main.py init
python main.py dashboard    # http://localhost:5000
python create_user.py       # create a dashboard login
```

Other commands: `python main.py run | scrape | enrich | research | signals | status | report | schedule`, and `python main.py linkedin init | compose | export-daily | mark-sent | mark-accepted | mark-dm-sent | log-reply | daily-status`.

Dashboard pages: Overview, Leads, Lead detail, Contacts, Pipeline, LinkedIn, Opportunities, Signals, Outreach, plus CSV exports and a small JSON API.

## Database tables (historical snapshot)

The local and cloud databases contain different historical snapshots. Exact row counts are omitted from this shared handover; verify the approved live environment before presenting metrics.

The schema includes `companies`, `contacts`, `leads`, `linkedin_outreach`, `outreach_log`, `prospect_signals`, `apollo_credit_log`, `scrape_runs`, and `users`.

## Proven rules worth keeping

* **Dedup:** normalise company names and match exact names first. Near matches merge only when brand tokens are identical, and are checked by hand. Contacts match by Apollo ID or email first, then by name plus company.
* **Data quality:** bad source rows are flagged and left out, never guessed.
* **Credits:** confirm Apollo credit cost before any enrichment spend; every spend is logged in `apollo_credit_log`.
* **LinkedIn:** messages are drafted by AI and sent by a person, with a daily cap of 15. No browser automation, to protect the account.
* **Sourcing by sector:** Apollo works well for real estate and manufacturing, food needs a mix, and agri and aqua need web sources.
* **References:** reference clients used in outreach are a locked list with locked scope descriptions; the AI may not invent or stretch them.

## Known gaps

1. Data lives in three places (local SQLite, Turso, Excel working copies) with manual sync.
2. Live outbound since August (Apollo territory sequences per rep, weekly call databases, call outcomes) is not captured in the platform.
3. Single operator design: no lead ownership, territories or roles for a sales team.
4. No integration with Dynamics 365 CRM, where reps manage leads, opportunities and proposal approvals.
5. Some one off scripts in the root folder reference specific record IDs from past runs and are kept for reference only.
6. Some legacy scraper modules, one-off scripts, and sector definitions describe earlier or experimental workflows; confirm whether each is active before reusing it. The README and system-design handover describe the current intended project state.

## Requirements from the 17 November session

| Phase | Scope | Done when |
|---|---|---|
| 1. Lead generation | Apollo campaigns, replies and call outcomes inside the system | Reps work without opening Apollo |
| 2. Signals | LinkedIn activity and website changes at target accounts | The owning rep gets an alert |
| 3. One source of truth | All sales activity in one place, with an upper management dashboard | Leadership reports come from one source |

Also requested: the team's recommendation on which agents to build and the data analytics layer, and a plan for a possible Apollo exit next year (collect and store data with remaining credits, then run campaigns from the system).

## Open decisions for the December meeting

1. Source of truth: Dynamics 365 CRM, a new platform, or a hybrid
2. Build approach: Claude, Copilot Studio, or both
3. Hosting and data location for prospect data
4. Phase 1 scope, timeline and owners

Project contact: confirm through the approved internal directory before distribution.
