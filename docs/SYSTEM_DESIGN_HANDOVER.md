# Lead Generation Platform: System Design and Handover

## 1. Purpose and status

This document explains the existing Pioneers IT lead-generation prototype and proposes a phased direction for a new enterprise system. It is intended for business, sales, architecture, data, and engineering stakeholders.

**Important distinction:** the "Current system" sections describe code and workflows in this repository. The "Recommended enterprise design" and "Build phases" sections are proposals, not features that have already been built or approved.

## 2. Executive summary

The prototype helps sales teams find UAE target companies, enrich company and contact information, identify potential buying intent, rank leads, prepare personalised sales context, and track a limited manual LinkedIn workflow.

The application is useful as a proof of concept and as a source of tested business rules. It is not yet a reliable enterprise source of truth: the deployment is a small Flask dashboard, data is split between local SQLite, Turso, and spreadsheet workflows, sales ownership and CRM integration are incomplete, and email/call activity is not fully captured.

For a new system, first decide whether the existing corporate CRM (notably Dynamics 365, if it is the chosen platform) remains authoritative for accounts, contacts, opportunities, and sales ownership. Prefer extending that system with governed lead intelligence and workflow services over creating a competing CRM.

## 3. What the current system does

1. **Find companies:** `ScraperAgent` uses a Claude-generated plan and registered UAE sources: Yellow Pages AE, Zawya, Gulfood, and Gulfood Manufacturing. It stores newly found company records and a scrape-run record.
2. **Create and enrich leads:** `EnrichmentAgent` creates a new lead for companies that do not yet have one, calls Apollo for company/contact data, records credit usage, evaluates buying signals, and updates lead qualification and score.
3. **Scan additional signals:** `SignalAgent` can run a Google News search for a selected sector. It stores these observations in `prospect_signals`. This is a separate CLI workflow, not a step in the scheduled full pipeline.
4. **Prepare sales context:** `ResearchAgent` calls Claude to draft a personalisation line, likely pain point, and relevant reference-client name for contacts.
5. **Support sales review:** The authenticated Flask dashboard provides overview, leads, lead details, contacts, pipeline, LinkedIn, opportunities, signals, and outreach views, plus exports and limited JSON endpoints.
6. **Support manual LinkedIn activity:** `LinkedInAgent` drafts and queues messages, exports a daily spreadsheet, and records status/reply information. A person sends messages; the workflow is capped at 15 connection requests per day.
7. **Run scheduled work:** `PipelineScheduler` runs scrape, enrich, and research on a configured interval, and creates a weekly report. It does not automatically run the separate Google News scan or send email campaigns.
8. **Run email outreach:** Email campaigns currently operate outside this repository (Apollo sequences); the application does not provide a complete email campaign or reply-management workflow.

## 4. Current logical architecture

```mermaid
flowchart LR
    subgraph Triggers["Ways a run starts"]
        CLI[main.py CLI]
        Scheduler[APScheduler]
        Web[Flask dashboard]
    end
    CLI --> Pipeline[Pipeline functions]
    Scheduler --> Pipeline
    Web -->|in-process background thread| Pipeline

    subgraph Discovery["Company discovery"]
        Sources[UAE directory and trade-show sites]
        Planner[Claude source/keyword plan]
        Scraper[ScraperAgent and registered scrapers]
        Sources --> Scraper
        Planner <--> Scraper
    end
    Pipeline --> Scraper

    subgraph Enrichment["Enrichment and qualification"]
        Enrich[EnrichmentAgent]
        Apollo[Apollo API]
        Claude[Claude qualification and research API]
        Engine[SignalEngine and playbooks]
        Enrich <--> Apollo
        Enrich <--> Claude
        Enrich --> Engine
    end
    Pipeline --> Enrich

    subgraph OtherFlows["Separate operator workflows"]
        News[Google News]
        SignalAgent[SignalAgent]
        Research[ResearchAgent]
        LinkedIn[LinkedInAgent]
        Excel[Daily Excel send list]
        Human[Sales representative sends manually]
        CLI --> SignalAgent
        News --> SignalAgent
        CLI --> Research
        CLI --> LinkedIn
        LinkedIn --> Excel --> Human
        Human -->|operator records result with CLI| LinkedIn
    end

    DB[(Active SQLAlchemy database: local SQLite or deployed Turso)]
    Scraper -->|company records and run metrics| DB
    DB -->|companies and new leads| Enrich
    Enrich -->|companies, contacts, leads, signals, credit log| DB
    SignalAgent -->|prospect_signals| DB
    DB -->|contact/company context| Research
    Research <--> Claude
    Research -->|personalisation fields| DB
    DB <--> LinkedIn
    DB --> Dashboard[Dashboard reads and workflow updates]
    DB --> Report[Weekly report generator]
    Scheduler --> Report
```

The diagram is conceptual: the models persist through SQLAlchemy and the active database engine; the separately shown tables are not separate database services.

### Current component responsibilities and connections

| Component | Input | What it does | Output and connection |
|---|---|---|---|
| `main.py` CLI | Operator command and options | Initializes storage and invokes a pipeline phase or operator workflow. Paid enrichment may ask for confirmation. | Direct Python calls to agents; reads configuration from `config/settings.py`. |
| `PipelineScheduler` | Interval and weekly cron configuration | Starts the full scrape-enrich-research sequence and weekly report in the scheduler process. | Direct Python calls to the same agents and report generator. It is not a durable job queue. |
| Flask dashboard | Authenticated HTTP request | Reads records for pages/exports and allows selected lead/pipeline updates. Pipeline trigger routes start in-process background threads. | SQLAlchemy/database calls; user session handled by Flask-Login. Long-running work can be lost if the web process restarts. |
| Source scrapers | Sector, keywords, result limit | Request and parse records from registered UAE sources; map them to `RawCompany` objects. | HTTP requests to public websites/APIs; returns data to `ScraperAgent`. Only sources in its registry run in the current discovery flow. |
| `ScraperAgent` | Claude plan or fallback plan | Chooses registered source/sector work, invokes scrapers, skips exact case-insensitive company-name or exact-domain matches, and stores new company records. | Claude API for planning; `get_db()`/SQLAlchemy for `companies` and `scrape_runs`. |
| `EnrichmentAgent` | Company/lead records eligible for enrichment | Checks credit capacity, enriches company/contact data, applies signal logic and AI qualification, and updates lead state. | Apollo API, Claude API, `SignalEngine`, and database writes to company/contact/lead/signal/credit-log records. |
| `CreditTracker` | Operation and configured limits | Checks usage and records provider-credit consumption to help prevent unexpected spend. | Reads/writes credit state through the database; used by `EnrichmentAgent`. |
| `SignalEngine` and playbooks | Company attributes and observed signals | Applies configured keyword/rule weights, signal decay, and stacked scoring. | Returns scored signal results to enrichment/qualification logic; configuration lives in `config/signal_playbooks.py`. |
| `SignalAgent` | Sector and look-back period | Searches Google News and stores discrete source observations. | News search request -> `prospect_signals` table. Started separately from the scheduled full pipeline. |
| `ResearchAgent` | Contact, company, lead, and playbook context | Generates a short personalisation line, likely pain point, and reference-client suggestion. | Claude API; reads and updates contact fields in the database. |
| `LinkedInAgent` | Eligible contacts and message angle | Drafts/queues messages, enforces the daily connection-request cap, exports a send list, and records operator-reported outcomes. | Claude API and `linkedin_outreach`; writes an Excel file for manual sending. It does not automate LinkedIn sending. |
| SQLAlchemy database layer | Model queries and transactions | Maps application objects to the active relational database and manages sessions. | Local SQLite by default; Turso is selected when both Turso environment variables are present. |
| Weekly report generator | Database metrics and report configuration | Builds the weekly pipeline summary and optionally emails it using configured SMTP. | HTML report file and optional SMTP delivery. |

### Current end-to-end data flow

1. **Start:** an operator runs a CLI command, APScheduler starts a configured job, or an authenticated dashboard route triggers a limited background run.
2. **Discover:** `ScraperAgent` asks Claude for a constrained plan (or uses its fallback plan), requests source pages/API data, and normalizes results into `RawCompany` values.
3. **Persist discoveries:** `ScraperAgent` filters missing names and exact name/domain duplicates, then writes new `companies` and one `scrape_runs` record through SQLAlchemy.
4. **Create lead work:** `EnrichmentAgent` creates `NEW` lead records for companies without leads, then selects eligible company/lead records for enrichment.
5. **Enrich and qualify:** `EnrichmentAgent` checks Apollo credit limits, calls Apollo, maps company/contact details, evaluates signals and qualification, and stores updates to the relevant tables. Paid provider usage must be treated as an explicit operational cost.
6. **Research:** `ResearchAgent` loads contact and company context, asks Claude for the defined JSON fields, and writes the generated values back to the contact.
7. **Review and act:** sales users review records in the dashboard. For LinkedIn, the operator generates a queue, exports the Excel send list, sends manually, and records outcomes. Email sequences remain outside this application.
8. **Report:** the scheduler can generate the weekly report from stored pipeline data and send it if SMTP is configured.
9. **Optional signal scan:** an operator separately runs `SignalAgent`; its observations go to `prospect_signals`. This does not currently feed the full scheduled run automatically.

### Current connection/interface map

| From | To | Current connection | Data exchanged |
|---|---|---|---|
| CLI / scheduler | Agents and reports | In-process Python function calls | Options, limits, sector, run results |
| Dashboard | Agents | In-process thread for selected pipeline actions | Trigger request; status is surfaced through flash/UI and database run records |
| ScraperAgent | Claude | Anthropic SDK HTTPS API call | Constrained sector/source plan; fallback plan on planning failure |
| ScraperAgent / scrapers | Directory and trade-show sources | Source-specific HTTP requests/parsing | Company name, website/domain, location, sector, raw source data |
| Agents / dashboard / reports | Database | SQLAlchemy sessions; some existing SQL paths use raw SQL | Company, contact, lead, signal, outreach, run, and usage records |
| EnrichmentAgent | Apollo | Apollo client HTTPS API calls | Company/contact enrichment requests and provider responses |
| ResearchAgent / LinkedInAgent | Claude | Anthropic SDK HTTPS API calls | Context and generation request; structured text response |
| SignalAgent | Google News search | Search workflow in the signal agent | News result/source, excerpt, date, and signal classification |
| LinkedInAgent | Human operator | Excel export plus CLI status commands | Drafts out; sent/accepted/reply status back |
| Dashboard / report | Database | SQLAlchemy and selected raw SQL queries | Read views, exports, summary metrics, and selected updates |

The current links are mostly synchronous direct calls, not message-bus events. The dashboard's background thread is process-local and should not be treated as a durable or retryable job mechanism.

### Current data entities

| Entity/table | Purpose |
|---|---|
| `companies` | Company identity, sector, location, firmographics, technologies, source/provider identifiers |
| `contacts` | People linked to companies, contact details, job details, and generated personalisation |
| `leads` | Qualification state, score, urgency, assignment field, and link to company/contact |
| `signals` | Scored signal-engine observations used in lead prioritisation |
| `prospect_signals` | Separate sourced news/intent observations with excerpt, date, and strength |
| `scrape_runs` | Pipeline run/source metrics and errors |
| `apollo_credit_log` | Provider credit usage history |
| `linkedin_outreach` | LinkedIn draft, queue, status, follow-up, and reply fields |
| `outreach_log` | Basic channel-level touch and reply tracking |
| `users` | Dashboard login, password hash, role label, active state, and last login |

## 5. Recommended enterprise target design

This is a vendor-neutral logical design. Select cloud products only after security, data-residency, CRM, licensing, and operations requirements are agreed.

```mermaid
flowchart LR
    subgraph Users["Users and access"]
        Users1[Sales, operations, leadership]
        IdP[Corporate identity provider: SSO, MFA, roles]
        UI[Sales workspace]
    end
    Users1 --> UI
    IdP -->|identity and claims| UI
    UI -->|HTTPS, user identity, request| API[Application API and policy checks]

    subgraph Ingestion["Ingestion boundary"]
        Sources[Approved external sources]
        CRMIn[CRM change feed or API]
        Imports[Approved file imports]
        Adapters[Source-specific connector adapters]
        Intake[Validation and consent/suppression checks]
        Evidence[(Restricted source evidence)]
        Queue[(Durable queue / event bus)]
        Sources --> Adapters
        CRMIn --> Adapters
        Imports --> Adapters
        Adapters --> Intake
        Intake --> Evidence
        Intake -->|accepted record/job| Queue
    end

    Queue --> Normalize[Normalization and entity resolution]
    Normalize -->|canonical company/contact/lead| Core[(Governed operational store)]

    subgraph Processing["Background processing"]
        Workers[Enrichment and signal workers]
        ProviderAdapters[Provider adapter layer]
        Providers[Approved data/news providers]
        Score[Explainable scoring and qualification]
        Review[Human review and assignment]
        Queue --> Workers
        Workers <--> ProviderAdapters
        ProviderAdapters <--> Providers
        Workers --> Score
        Score -->|score, evidence, reason| Core
        Core --> Review
        Review -->|approved changes| Core
    end

    API <--> Core
    API -->|authorized actions| Review
    Core <--> Sync[CRM sync service: mapping, ownership, conflict handling]
    Sync <--> CRM[Corporate CRM]
    Review --> Outreach[Approved outreach workflow]
    Outreach -->|approved activity| Sync

    Core --> CDC[Governed analytics feed]
    CDC --> Warehouse[(Analytics store)]
    Warehouse --> BI[Leadership and team reporting]

    Secrets[Secrets manager] -. provider credentials .-> Adapters
    Secrets -. provider credentials .-> ProviderAdapters
    Audit[Central audit, logs, metrics, traces] -. telemetry .-> API
    Audit -. telemetry .-> Queue
    Audit -. telemetry .-> Workers
    Audit -. telemetry .-> Sync
```

### Enterprise component responsibilities and connections

| Component | Responsibility | Connects to / contract |
|---|---|---|
| Sales workspace | User-facing search, lead review, assignment, activity history, and reports. | Calls the application API over authenticated HTTPS; never connects directly to provider APIs or the database. |
| Corporate identity provider | Authenticates users and supplies group/role claims; supports SSO and MFA. | Issues identity claims to the workspace/API; the API maps claims to role, territory, and record-level policy. |
| Application API and policy checks | Validates request, authorization, input, and business rules; exposes versioned application operations. | Reads/writes operational services; submits long-running work to the job/event system; emits audit events. |
| Connector adapters | Encapsulate source-specific authentication, rate limits, pagination, mapping, and provider error handling. | Convert external APIs/files into a canonical inbound envelope; credentials come from the secrets manager, not source code. |
| Intake and validation | Checks required fields, source permission, consent/suppression state, schema, and basic quality before accepting a record. | Stores provenance/evidence; publishes accepted work to the durable queue; rejected records receive a reason and are reviewable. |
| Restricted evidence store | Preserves approved source excerpts/documents and provider response references for traceability. | Linked to a record by evidence ID, source, timestamp, and retention policy; access is more restricted than normal lead fields. |
| Durable queue / event bus | Decouples web requests from long-running work and supports retry, deduplication, dead-lettering, and replay. | Carries versioned event/job envelopes with event ID, correlation ID, record ID, source, timestamp, and idempotency key. |
| Normalization and entity resolution | Converts provider-specific fields into canonical fields; matches companies/contacts and flags ambiguous matches. | Reads intake jobs; writes accepted canonical records to the operational store and routes uncertain matches for human review. |
| Operational data store | Holds current governed company/contact/lead state, ownership, signal summaries, and workflow status. | Accessed through application/service interfaces; is authoritative only for the domains assigned to it by the CRM ownership decision. |
| Enrichment and signal workers | Enriches records and discovers/updates signals without blocking user requests. | Consumes queue work; calls provider adapters; writes results and evidence references; publishes completion/failure events. |
| Provider adapter layer | Provides replaceable APIs for enrichment/news vendors and applies per-provider limits and cost accounting. | Translates internal requests/results to/from provider-specific API schemas; supports swapping Apollo without rewriting workflows. |
| Scoring and qualification | Applies versioned, explainable business rules and records features/evidence/reasons behind a score. | Reads canonical records/signals; writes score, rule version, timestamp, and explanation; routes borderline records to review. |
| Human review and assignment | Lets authorized users accept/reject, correct data, assign ownership, or approve outreach. | Uses the API; records actor, timestamp, previous/new values, reason, and next workflow action in the audit trail. |
| CRM sync service | Maps owned fields, resolves update conflicts, retries transient failures, and prevents duplicate creates. | Uses the CRM API/change feed and an outbox/inbox pattern; stores external IDs, sync checkpoints, and failure status. |
| Approved outreach workflow | Creates compliant tasks/drafts and records channel activity; gates sending on policy and user approval. | Reads suppression/consent and ownership state; syncs approved activities to CRM; does not bypass channel rules. |
| Analytics feed and store | Publishes governed history/snapshots and metric definitions for reporting. | Consumes controlled change data/events from operational services; dashboards query analytics, not the production write path. |
| Secrets manager and observability | Protects credentials and captures service health, cost, failures, latency, and security-relevant activity. | Secrets are fetched with workload identity; logs/metrics/traces carry correlation IDs and exclude unnecessary personal data. |

### Proposed event and API contracts

These are design conventions for the new build, not interfaces that exist in the prototype:

- Every asynchronous message should include `event_id`, `event_type`, `schema_version`, `occurred_at`, `correlation_id`, `source`, `record_type`, `record_id`, and an `idempotency_key`.
- Keep event payloads minimal. Put large/raw evidence in controlled storage and pass an evidence reference instead of copying sensitive content through queues.
- Use explicit lifecycle events such as `CompanyDiscovered`, `EnrichmentRequested`, `EnrichmentCompleted`, `SignalObserved`, `LeadScored`, `LeadReviewUpdated`, and `CrmSyncFailed`.
- Consumers must be idempotent: receiving the same event twice must not create duplicate companies, contacts, or CRM activities. Prevent duplicate provider calls/charges where provider idempotency is available; otherwise record each invocation and reconcile provider usage.
- Use a transactional outbox for changes that must both persist locally and publish to the queue; use an inbox/deduplication record for consumed events.
- Version REST endpoints and message schemas; reject or quarantine unsupported versions rather than silently misinterpreting them.

### Proposed enterprise data flow

1. **Authenticate and authorize:** a user signs in through corporate SSO/MFA. The API checks role, territory, and record policy for every requested action.
2. **Accept a source:** a connector receives an approved CRM change, provider result, or import. The intake layer validates the source, fields, and suppression/consent rules.
3. **Preserve provenance:** the source, collection time, provider record ID, evidence reference, and retention class are stored so later users can explain where data came from.
4. **Queue work durably:** intake publishes an idempotent job. The web request returns a job/reference ID instead of waiting for all providers to respond.
5. **Normalize and resolve:** a worker maps fields into the canonical model, matches known records, and sends uncertain matches to a review queue instead of guessing.
6. **Enrich and score:** background workers call approved providers through adapters, track cost, detect signals, and store evidence-backed, versioned scores.
7. **Review and assign:** an authorized person validates high-impact/ambiguous results, accepts or rejects leads, assigns ownership, and approves permitted outreach.
8. **Synchronize CRM:** an integration service applies field ownership rules, creates/updates CRM records idempotently, tracks checkpoints, and retries recoverable failures.
9. **Analyze:** governed changes feed a reporting store; leadership metrics are defined once and reconciled to the CRM/source of truth.
10. **Operate safely:** monitoring, audit, alerts, retention/deletion, backup, and recovery apply across the entire flow.

### Enterprise design principles

- **One authoritative record:** agree which platform owns each data domain. If Dynamics 365 is authoritative, treat this platform as an intelligence/workflow extension and synchronise with explicit ownership rules; do not silently create a competing account and opportunity master.
- **Modular connectors:** isolate each provider and CRM connector behind a stable interface. Provider replacement (including a future Apollo exit) should not require rewriting lead workflows.
- **Reliable asynchronous processing:** use durable jobs/events with retries, idempotency, dead-letter handling, run status, and replay controls. Do not rely on an in-process web thread for long-running business jobs.
- **Governed identity and data quality:** maintain source, observation time, confidence, and update history; use deterministic matching and a review queue for ambiguous company/contact matches.
- **Explainable AI assistance:** store the evidence and prompt/model version for generated recommendations; keep scoring rules inspectable and require human approval for consequential qualification or outbound actions.
- **Enterprise access and audit:** use corporate SSO/MFA, role- and territory-aware access, least privilege, audited changes, encryption in transit/at rest, and controlled secrets. The existing login role field is not a full enterprise authorization model.
- **Privacy and retention:** define lawful sourcing, consent/objection suppression, regional storage, retention/deletion, and access policies for personal contact data before expanding ingestion or outreach.
- **Operational resilience:** separate web/API, workers, database, and analytics workloads; add backups and tested restore, monitoring/alerts, capacity planning, and deployment rollback.
- **Analytics without production query risk:** publish governed, documented metrics to an analytics store rather than allowing leadership reporting to overload the operational database.

## 6. Repository file map

### Application code

| Path | Role |
|---|---|
| `main.py` | Click CLI for initialization, pipeline phases, dashboard, scheduling, reports, signals, and LinkedIn operations |
| `agents/scraper_agent.py` | Current UAE company-discovery orchestration and source registry |
| `agents/enrichment_agent.py` | Apollo enrichment, credit controls, lead qualification, and signal scoring |
| `agents/research_agent.py` | Claude-generated contact personalisation and pain-point context |
| `agents/signal_agent.py` | Separate Google News signal scan and persistence workflow |
| `agents/linkedin_agent.py` | Human-operated LinkedIn message queue, export, and status tracking |
| `scrapers/` | Shared scraper types and source-specific implementations; not every scraper file is in the active `ScraperAgent` registry |
| `enrichment/apollo_client.py` | Apollo API wrapper and mapped company/contact results |
| `enrichment/credit_tracker.py` | Apollo usage tracking and budget checks |
| `enrichment/signal_engine.py`, `enrichment/signal_detector.py` | Signal detection, decay, stacking, and scoring support |
| `database/models.py`, `database/auth_models.py` | Operational and dashboard-user data models |
| `database/db.py` | SQLAlchemy engine, session management, local SQLite/Turso selection, and lightweight schema adjustments |
| `dashboard/app.py`, `dashboard/auth.py` | Dashboard routes, login/session behavior, and access checks |
| `dashboard/templates/`, `dashboard/static/` | Rendered pages and assets |
| `config/settings.py` | Environment-based runtime configuration |
| `config/sectors.py`, `config/signal_playbooks.py` | Sector/ICP criteria and configurable signal rules |
| `scheduler/pipeline_scheduler.py` | Recurring pipeline and report jobs |
| `reports/weekly_report.py` | Weekly report generation and optional email delivery |

### Operations, documentation, and tests

| Path | Role |
|---|---|
| `requirements.txt`, `.env.example` | Python dependencies and placeholder configuration |
| `render.yaml` | Current Render web-service configuration |
| `docs/schema.sql` | Schema reference; compare with the runtime database before using as a migration source |
| `docs/LINKEDIN_BUILD_SPEC.md`, `migrations/` | LinkedIn workflow specification and migration |
| `tests/` | Pytest coverage for selected models, dashboard, scrapers, Apollo client, and signal detection |
| `create_user.py`, `migrate_to_turso.py`, `patch_db_turso.py` | Operational setup and database migration utilities |
| Root `import_*`, `load_*`, `sync_*`, `export_*`, `*_contacts.py`, and `check_*` scripts | One-off imports, data repair, exports, or diagnostics; inspect and validate individually before reuse |
| Root `.xlsx`, `.csv`, `.db`, and `logs/` files | Operational data snapshots/exports/logs, not application source; may contain personal or confidential data |

Do not treat every root script or spreadsheet as a supported product feature. Do not circulate database files, contact exports, or real environment files as part of a general handover.

## 7. What is useful to carry forward

1. **Business workflow already demonstrated:** discovery, enrichment, qualification, research, sales review, and manual outreach form a concrete starting point for requirements.
2. **Domain model starting point:** companies, contacts, leads, signals, outreach history, and provider-credit records describe the essential business concepts.
3. **Signal playbooks:** `config/signal_playbooks.py` captures signal categories, relative weights, decay periods, and sales angles. Revalidate each rule with sales users and keep the resulting scores explainable.
4. **Provider cost awareness:** the credit tracker, daily/monthly limits, usage log, and confirmation prompts are valuable safeguards. Preserve cost attribution when adding providers.
5. **Human-in-the-loop outreach:** drafting and queueing messages for a person to send is an important compliance and account-safety boundary.
6. **Useful interfaces:** CLI commands, dashboard pages, exports, and weekly reporting show how operators currently work and can inform enterprise user stories.
7. **Existing tests:** reuse relevant test cases as behavioral examples, then add coverage for the redesigned services, permissions, integrations, idempotency, and failure recovery.
8. **Historical data and operational knowledge:** use approved, quality-checked records as migration candidates, not as guaranteed clean master data.

## 8. Gaps and risks to address before enterprise use

- The local SQLite database, Turso database, and spreadsheet working copies can diverge; synchronization is manual.
- Render hosts the dashboard, while local CLI workflows hold paid-provider credentials. This separation is intentional in the prototype but leaves operational coordination and data consistency gaps.
- There is no Dynamics 365 integration, complete activity capture, or enterprise lead ownership/territory workflow.
- Email campaigns/replies and call outcomes are not fully represented in the application.
- Dashboard authentication exists, but roles, permissions, and team/territory isolation are not comprehensively implemented.
- `ScraperAgent` currently deduplicates by case-insensitive exact company name and domain. This is not sufficient entity resolution for enterprise-scale data.
- Data source provenance, confidence, retention, consent/objection handling, and deletion workflows need explicit design.
- The runtime schema has evolved through model creation, hand-written migrations, and lightweight alterations. Rebuild with versioned migrations and environment parity.
- Some legacy scraper modules and generic sector definitions may not describe the active UAE-focused implementation. Confirm which code paths are in use before reusing them.
- Counts in `HANDOVER.md` are dated snapshots, not live service metrics; re-check the correct environment before presenting current volumes.

## 9. Recommended build phases

Each phase should have a named business owner, technical owner, measurable acceptance criteria, and a go/no-go review before the next phase.

| Phase | Goal and key work | Exit criteria |
|---|---|---|
| **0. Discovery and decisions** | Confirm target users, current sales process, data owner/source of truth, CRM choice, regions, privacy constraints, provider contracts, data migration scope, and success metrics. | Signed-off scope and domain ownership; architecture/security decisions recorded; baseline metrics agreed. |
| **1. Enterprise foundation** | Establish environments, identity/SSO/MFA, roles and territories, secrets management, CI/CD, versioned database migrations, audit events, monitoring, backup/restore, and API conventions. | Security and operations review passes; restore and deployment rollback are demonstrated. |
| **2. Core records and ingestion** | Define company/contact/lead identifiers and ownership; build import/source connectors, validation, provenance, deduplication, merge review, and replayable ingestion. | Reconciled pilot dataset with agreed quality thresholds; duplicate and failed-import handling proven. |
| **3. Enrichment and buying signals** | Add provider adapters, budget controls, provider replacement path, signal source tracking, decay, explainable scores, and human review. | Measured enrichment quality/cost; failed jobs recover safely; users can see why a lead was ranked. |
| **4. Sales workflow and CRM integration** | Implement assignment, territory ownership, status transitions, tasks, notes, approvals, and bidirectional CRM sync with explicit conflict rules. Capture calls, email replies, and outreach activity where approved. | CRM synchronization is auditable and repeatable; sales users complete a pilot workflow without spreadsheet workarounds. |
| **5. Analytics and leadership reporting** | Define shared metric definitions and dimensions; publish governed data to reporting/warehouse layer; create role-appropriate team and executive dashboards. | Metrics reconcile to the agreed source of truth and can be traced to source records. |
| **6. Pilot, hardening, and rollout** | Run a limited team/sector pilot; test load, access controls, privacy/deletion, provider failure, incident response, and user training; resolve pilot feedback. | Business acceptance, security sign-off, operational runbooks, support ownership, and release criteria are met. |
| **7. Scale and improve** | Expand teams, sectors, and data sources; tune quality and conversion measures; plan provider transitions and continuous evaluation of AI-assisted outputs. | Adoption and quality targets hold at larger scale; ongoing owners and service-level targets are in place. |

### Suggested first release scope

Keep the first production release focused: a governed company/contact/lead record, one approved source of truth, one or two reliable ingestion sources, explainable lead prioritisation, assigned sales ownership, a review workflow, and an auditable CRM sync. Defer autonomous outreach, broad scraping, and advanced predictive analytics until data quality, consent, and process ownership are proven.

## 10. Decisions needed from stakeholders

1. Is Dynamics 365 the authoritative system for accounts, contacts, leads, opportunities, and activities, or is another system authoritative?
2. Which users, roles, territories, and approval levels are required for the first release?
3. Which countries/regions may store prospect data, and what retention, consent, suppression, and deletion rules apply?
4. Which data sources/providers are approved, and what are their contractual and credit limits?
5. Which outreach channels must be in the first release, and which actions must remain human-approved?
6. What business outcomes define success (for example, qualified-lead acceptance, conversion, data freshness, cost per accepted lead, or time saved)?
7. What cloud, availability, recovery, support, and compliance requirements must the enterprise design satisfy?

## 11. Handover recommendation

Use the prototype to inform requirements and preserve validated business rules, not as the production architecture blueprint. Begin with Phase 0 and resolve the CRM/source-of-truth decision before committing to a replacement database or duplicating CRM workflows. Treat all records, exports, and credentials according to company privacy and information-security policy.
