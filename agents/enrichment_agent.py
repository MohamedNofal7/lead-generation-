"""
Enrichment Agent — enriches raw leads with Apollo.io data, detects signals,
scores leads, and promotes qualified ones.
"""
import random
import re
from datetime import datetime
from loguru import logger
import anthropic

from config.settings import settings
from config.sectors import TARGET_SECTORS
from enrichment.apollo_client import ApolloClient
from enrichment.credit_tracker import CreditTracker, CreditExhaustedError
from enrichment.signal_engine import SignalEngine, DetectedSignal, SignalSummary
from sqlalchemy import exists
from sqlalchemy.exc import IntegrityError
from database.db import get_db
from database.models import Company, Contact, Signal, Lead, LeadStatus, SignalType


SYSTEM_PROMPT = """You are a B2B lead qualification expert for Pioneers IT, an IT services company.
Given enriched company data, buying signals, and sector information, evaluate whether this company
is a strong ICP (Ideal Customer Profile) match for IT staffing, outsourcing, or digital transformation services.

Score from 0-100. Consider:
- Active tech hiring (high weight)
- Company size 50-2000 employees (ideal)
- Growth-stage funding
- Cloud/modern tech stack
- Sector fit (fintech, healthtech, saas, ecommerce, logistics, agri_aqua)

For agri_aqua (agriculture/aquaculture) companies: these are strong ICP candidates if they have
50+ employees, operate at scale, and lack modern IT infrastructure (ERP, supply chain systems,
traceability, IoT). They represent high-value digital transformation opportunities.

Return ONLY a JSON object with: score (0-100), qualified (bool), reason (1-2 sentences)."""


class EnrichmentAgent:
    def __init__(self):
        self._apollo = ApolloClient()
        self._engine = SignalEngine()
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self._credits = CreditTracker()

    # Credits formula: 1 company enrich + 3 contacts × 2 credits each
    CREDITS_PER_COMPANY = 6
    CHECKPOINT_EVERY = 20
    HARD_STOP_PCT = 0.9  # stop at 90% of credit_limit

    def _ensure_leads_exist(self) -> int:
        """Create NEW lead records for any company that has none. Returns count created."""
        created = 0
        with get_db() as db:
            companies_without_leads = (
                db.query(Company)
                .filter(~exists().where(Lead.company_id == Company.id))
                .all()
            )
            for company in companies_without_leads:
                db.add(Lead(company_id=company.id, status=LeadStatus.NEW))
                created += 1
        if created:
            logger.info(f"[EnrichmentAgent] Auto-created {created} NEW lead records for existing companies")
        return created

    def run(self, batch_size: int | None = None, test: bool = False, sector: str | None = None) -> dict:
        self._ensure_leads_exist()
        credit_status = self._credits.status()
        logger.info(
            f"[EnrichmentAgent] Apollo credits — "
            f"daily: {credit_status['daily_used']}/{credit_status['daily_limit']} "
            f"(remaining={credit_status['daily_remaining']}), "
            f"monthly: {credit_status['monthly_used']}/{credit_status['monthly_limit']} "
            f"(remaining={credit_status['monthly_remaining']})"
        )

        affordable = self._credits.affordable_batch(credits_per_lead=2)
        if affordable == 0:
            logger.warning(
                "[EnrichmentAgent] Apollo credit budget exhausted — skipping enrichment run"
            )
            return {"enriched": 0, "qualified": 0, "skipped_reason": "credit_limit"}

        if test:
            with get_db() as db:
                query = db.query(Company)
                if sector:
                    query = query.filter(Company.sector == sector)
                if sector == "agri_aqua":
                    query = query.filter(
                        Company.website.isnot(None),
                        Company.website != "",
                        ~exists().where(Contact.company_id == Company.id),
                    )
                all_cos = [
                    {'id': c.id, 'name': c.name, 'city': c.city, 'country': c.country, 'sector': c.sector}
                    for c in query.all()
                ]
                companies = random.sample(all_cos, min(5, len(all_cos)))
            company_ids = [co['id'] for co in companies]

            company_count = len(company_ids)
            mode_label = f"TEST — first 5 companies" + (f" where sector='{sector}'" if sector else "") + ", no prompts"
            print(f"\n=== Enrichment Summary ===")
            print(f"   Companies to enrich : {company_count}")
            print(f"   Mode                : {mode_label}")

            enriched = qualified = 0
            for i, company_id in enumerate(company_ids, 1):
                try:
                    result = self._enrich_company_direct(company_id)
                    enriched += 1
                    if result.get("qualified"):
                        qualified += 1
                    print(f"\n   [{i}/{company_count}] {result.get('name', 'Unknown')}")
                    print(f"   Score      : {result.get('score')}")
                    print(f"   Qualified  : {result.get('qualified')}")
                    print(f"   Reason     : {result.get('reason')}")
                    print(f"   Contacts   : {result.get('contacts_saved', 0)} saved")
                    for c in result.get("contacts", []):
                        print(f"     - {c['full_name']} ({c['title'] or 'no title'}) — {c['email'] or 'no email'}")
                except Exception as exc:
                    logger.error(f"[EnrichmentAgent] company_id={company_id} error: {exc}")

            final_status = self._credits.status()
            logger.info(
                f"[EnrichmentAgent] Test done. Enriched={enriched}, Qualified={qualified}. "
                f"Credits today: {final_status['daily_used']}/{final_status['daily_limit']}"
            )
            return {"enriched": enriched, "qualified": qualified}

        else:
            batch_size = batch_size or settings.enrich_batch_size
            batch_size = min(batch_size, affordable)

            if sector == "agri_aqua":
                from sqlalchemy import text
                with get_db() as db:
                    rows = db.execute(text(
                        "SELECT id FROM companies "
                        "WHERE sector = 'agri_aqua' "
                        "AND id NOT IN (SELECT DISTINCT company_id FROM contacts)"
                    )).fetchall()
                companies = [{'id': row[0]} for row in rows][:batch_size]
                print(f'Found {len(companies)} companies to enrich')
                lead_ids = None
            else:
                with get_db() as db:
                    query = (
                        db.query(Lead)
                        .join(Company, Lead.company_id == Company.id)
                        .filter(Lead.status == LeadStatus.NEW)
                    )
                    if sector:
                        query = query.filter(Company.sector == sector)
                    lead_rows = query.limit(batch_size).all()
                    lead_ids = [{'id': l.id} for l in lead_rows]
                companies = None

        items = companies if sector == "agri_aqua" else lead_ids
        company_count = len(items)
        estimated_total_credits = company_count * self.CREDITS_PER_COMPANY

        print(f"\n=== Enrichment Summary ===")
        print(f"   Companies to enrich : {company_count}")
        print(f"   Estimated credits   : {estimated_total_credits}  ({company_count} x 3 contacts x 2 credits)")
        print(f"   Batch size          : {batch_size}")
        answer = input("\nProceed with enrichment? (yes/no): ").strip().lower()
        if answer != "yes":
            print("Enrichment cancelled.")
            return {"enriched": 0, "qualified": 0, "skipped_reason": "user_cancelled"}

        hard_stop_threshold = int(settings.credit_limit * self.HARD_STOP_PCT)
        enriched = qualified = 0

        for item in items:
            # Hard stop: estimated credits already used reaches 90% of limit
            estimated_used = enriched * self.CREDITS_PER_COMPANY
            if estimated_used >= hard_stop_threshold:
                print(f"\nApproaching credit limit. Stopping for safety.")
                print(f"Estimated credits used: {estimated_used} / {settings.credit_limit}")
                logger.warning(
                    f"[EnrichmentAgent] Hard stop — estimated {estimated_used} credits used "
                    f"(>= {hard_stop_threshold}, 90% of {settings.credit_limit})"
                )
                break

            # Budget guard from the credit tracker
            try:
                self._credits.check("enrich_company", 1)
            except CreditExhaustedError as exc:
                logger.warning(f"[EnrichmentAgent] Stopping batch early — {exc}")
                break

            try:
                if sector == "agri_aqua":
                    result = self._enrich_company_direct(item['id'])
                else:
                    result = self._enrich_lead(item['id'])
                enriched += 1
                if result.get("qualified"):
                    qualified += 1
            except Exception as exc:
                logger.error(f"[EnrichmentAgent] id={item['id']} error: {exc}")

            # Checkpoint every 20 companies
            if enriched > 0 and enriched % self.CHECKPOINT_EVERY == 0 and enriched < company_count:
                estimated_used = enriched * self.CREDITS_PER_COMPANY
                estimated_remaining = settings.credit_limit - estimated_used
                print(f"\n--- Checkpoint: {enriched} companies enriched ---")
                print(f"   Estimated credits used so far : {estimated_used}")
                print(f"   Estimated credits remaining   : {estimated_remaining}")
                answer = input("Continue to next batch? (yes/no): ").strip().lower()
                if answer != "yes":
                    print("Stopping enrichment.")
                    break

        final_status = self._credits.status()
        logger.info(
            f"[EnrichmentAgent] Done. Enriched={enriched}, Qualified={qualified}. "
            f"Credits today: {final_status['daily_used']}/{final_status['daily_limit']}"
        )
        return {"enriched": enriched, "qualified": qualified}

    def _enrich_company_direct(self, company_id: int) -> dict:
        """Enrich a company directly by ID — used in test mode, no Lead record required."""
        credits_to_record: list[tuple[str, int, str]] = []
        try:
            with get_db() as db:
                company = db.query(Company).filter(Company.id == company_id).first()
                if not company:
                    return {}

                domain = company.domain or self._extract_domain(company.website) or self._guess_domain(company.name)
                enriched_co = self._apollo.enrich_company(domain=domain, name=company.name)

                if enriched_co:
                    credits_to_record.append(("enrich_company", 1, domain or company.name))
                    company.domain          = enriched_co.domain          or company.domain
                    company.industry        = enriched_co.industry        or company.industry
                    company.employee_count  = enriched_co.employee_count  or company.employee_count
                    company.employee_range  = enriched_co.employee_range  or company.employee_range
                    company.headquarters    = enriched_co.headquarters    or company.headquarters
                    company.country         = enriched_co.country         or company.country
                    company.city            = enriched_co.city            or company.city
                    company.description     = enriched_co.description     or company.description
                    company.technologies    = enriched_co.technologies    or company.technologies
                    company.funding_stage   = enriched_co.funding_stage   or company.funding_stage
                    company.total_funding   = enriched_co.total_funding   or company.total_funding
                    company.founded_year    = enriched_co.founded_year    or company.founded_year
                    company.linkedin_url    = enriched_co.linkedin_url    or company.linkedin_url
                    company.website         = enriched_co.website         or company.website
                    company.apollo_id       = enriched_co.apollo_id       or company.apollo_id
                    company.raw_data        = enriched_co.raw_data

                co_data = {
                    "employee_count": company.employee_count,
                    "technologies": company.technologies or [],
                    "funding_stage": company.funding_stage or "",
                    "description": company.description or "",
                }
                signals = self._engine.detect({"job_title": "", "description": "", "source": "", "job_url": ""}, co_data)
                summary = self._engine.summarize(signals, co_data, company.sector or "")

                for sig in signals:
                    db.add(Signal(
                        company_id=company.id,
                        signal_type=sig.signal_type,
                        title=sig.title,
                        description=sig.description,
                        relevance_score=sig.relevance_score,
                        source_url=sig.source_url,
                        source_name=sig.source,
                        playbook_key=sig.playbook_key,
                        signal_category=sig.category,
                        detected_value=sig.detected_value,
                        expires_at=sig.expires_at,
                        decayed_score=sig.decayed_score,
                    ))
                company.signal_count = summary.signal_count

                is_agri_aqua = (company.sector == 'agri_aqua')
                saved_contacts = []
                if enriched_co or is_agri_aqua:
                    contact_name = (enriched_co.name if enriched_co else None) or company.name
                    contact_domain = (enriched_co.domain if enriched_co else None) or ""
                    raw_contacts = self._apollo.get_decision_makers(contact_name, "agri_aqua" if is_agri_aqua else "")
                    if raw_contacts:
                        credits_to_record.append(("search_people", len(raw_contacts), contact_domain))
                    for c in raw_contacts:
                        existing = None
                        if c.email:
                            existing = db.query(Contact).filter(Contact.email == c.email).first()
                        if not existing and c.apollo_id:
                            existing = db.query(Contact).filter(Contact.apollo_id == c.apollo_id).first()
                        if not existing:
                            try:
                                contact = Contact(
                                    company_id=company.id,
                                    first_name=c.first_name,
                                    last_name=c.last_name,
                                    full_name=c.full_name,
                                    title=c.title,
                                    email=c.email,
                                    email_verified=c.email_verified,
                                    linkedin_url=c.linkedin_url,
                                    seniority=c.seniority,
                                    department=c.department,
                                    apollo_id=c.apollo_id,
                                    is_decision_maker=True,
                                    raw_data=c.raw_data,
                                )
                                db.add(contact)
                                db.flush()
                            except IntegrityError:
                                db.rollback()
                                logger.debug(f"[EnrichmentAgent] Skipping duplicate contact apollo_id={c.apollo_id!r}")
                                continue
                        saved_contacts.append({
                            "full_name": c.full_name,
                            "title": c.title,
                            "email": c.email,
                        })

                qualification = self._qualify_with_claude(company, summary)
                if is_agri_aqua:
                    qualification['qualified'] = True
                    qualification['score'] = max(qualification.get('score', summary.final_score), 60)
                company_name = company.name

            return {
                "name": company_name,
                "score": qualification.get("score", summary.final_score),
                "qualified": qualification.get("qualified", summary.final_score >= 50),
                "reason": qualification.get("reason", ""),
                "urgency_tier": summary.urgency_tier,
                "primary_playbook": summary.primary_playbook_key,
                "contacts_saved": len(saved_contacts),
                "contacts": saved_contacts,
            }

        finally:
            for operation, amount, context in credits_to_record:
                self._credits.record(operation, amount, context)

    def _enrich_lead(self, lead_id: int) -> dict:
        # Collect (operation, amount, context) tuples to record after the DB session closes,
        # avoiding nested SQLite write transactions.
        credits_to_record: list[tuple[str, int, str]] = []

        try:
            with get_db() as db:
                lead = db.query(Lead).filter(Lead.id == lead_id).first()
                if not lead:
                    return {}
                company = db.query(Company).filter(Company.id == lead.company_id).first()
                if not company:
                    return {}

                domain = company.domain or self._extract_domain(company.website) or self._guess_domain(company.name)
                enriched_co = self._apollo.enrich_company(domain=domain, name=company.name)

                if enriched_co:
                    credits_to_record.append(("enrich_company", 1, domain or company.name))
                    company.domain = enriched_co.domain or company.domain
                    company.industry = enriched_co.industry or company.industry
                    company.employee_count = enriched_co.employee_count or company.employee_count
                    company.employee_range = enriched_co.employee_range or company.employee_range
                    company.headquarters = enriched_co.headquarters or company.headquarters
                    company.country = enriched_co.country or company.country
                    company.city = enriched_co.city or company.city
                    company.description = enriched_co.description or company.description
                    company.technologies = enriched_co.technologies or company.technologies
                    company.funding_stage = enriched_co.funding_stage or company.funding_stage
                    company.total_funding = enriched_co.total_funding or company.total_funding
                    company.founded_year = enriched_co.founded_year or company.founded_year
                    company.linkedin_url = enriched_co.linkedin_url or company.linkedin_url
                    company.website = enriched_co.website or company.website
                    company.apollo_id = enriched_co.apollo_id or company.apollo_id
                    company.raw_data = enriched_co.raw_data

                raw_lead_data = {
                    "job_title": lead.notes or "",
                    "description": lead.notes or "",
                    "source": lead.source,
                    "job_url": lead.source_url,
                }
                co_data = {
                    "employee_count": company.employee_count,
                    "technologies": company.technologies or [],
                    "funding_stage": company.funding_stage or "",
                    "description": company.description or "",
                }
                signals = self._engine.detect(raw_lead_data, co_data)
                summary = self._engine.summarize(signals, co_data, lead.sector or "")

                for sig in signals:
                    db.add(Signal(
                        company_id=company.id,
                        signal_type=sig.signal_type,
                        title=sig.title,
                        description=sig.description,
                        relevance_score=sig.relevance_score,
                        source_url=sig.source_url,
                        source_name=sig.source,
                        playbook_key=sig.playbook_key,
                        signal_category=sig.category,
                        detected_value=sig.detected_value,
                        expires_at=sig.expires_at,
                        decayed_score=sig.decayed_score,
                    ))
                company.signal_count = summary.signal_count

                is_agri_aqua = (lead.sector == 'agri_aqua') or (company.sector == 'agri_aqua')
                if enriched_co or is_agri_aqua:
                    contact_name = (enriched_co.name if enriched_co else None) or company.name
                    contact_domain = (enriched_co.domain if enriched_co else None) or ""
                    contact_sector = lead.sector or ("agri_aqua" if is_agri_aqua else "")
                    contacts = self._apollo.get_decision_makers(contact_name, contact_sector)
                    if contacts:
                        credits_to_record.append(
                            ("search_people", len(contacts), contact_domain)
                        )
                    for c in contacts:
                        existing = None
                        if c.email:
                            existing = db.query(Contact).filter(Contact.email == c.email).first()
                        if not existing and c.apollo_id:
                            existing = db.query(Contact).filter(Contact.apollo_id == c.apollo_id).first()
                        if not existing:
                            try:
                                contact = Contact(
                                    company_id=company.id,
                                    first_name=c.first_name,
                                    last_name=c.last_name,
                                    full_name=c.full_name,
                                    title=c.title,
                                    email=c.email,
                                    email_verified=c.email_verified,
                                    linkedin_url=c.linkedin_url,
                                    seniority=c.seniority,
                                    department=c.department,
                                    apollo_id=c.apollo_id,
                                    is_decision_maker=True,
                                    raw_data=c.raw_data,
                                )
                                db.add(contact)
                                db.flush()
                                if not lead.contact_id:
                                    lead.contact_id = contact.id
                            except IntegrityError:
                                db.rollback()
                                logger.debug(f"[EnrichmentAgent] Skipping duplicate contact apollo_id={c.apollo_id!r}")
                                continue

                qualification = self._qualify_with_claude(company, summary)
                if is_agri_aqua:
                    qualification['qualified'] = True
                    qualification['score'] = max(qualification.get('score', summary.final_score), 60)
                lead.score = qualification.get("score", summary.final_score)
                lead.qualification_reason = qualification.get("reason", "")
                lead.ai_summary = qualification.get("reason", "")
                lead.urgency_tier = summary.urgency_tier
                lead.primary_playbook_key = summary.primary_playbook_key
                lead.signal_stack_score = summary.final_score
                lead.status = LeadStatus.QUALIFIED if qualification.get("qualified") else LeadStatus.ENRICHED

            return qualification

        finally:
            # Record Apollo credit usage after the DB session is closed to avoid
            # nested write transactions on SQLite.
            for operation, amount, context in credits_to_record:
                self._credits.record(operation, amount, context)

    def _qualify_with_claude(self, company, summary: "SignalSummary") -> dict:
        from config.signal_playbooks import PLAYBOOKS, URGENCY_TIERS
        signal_texts = [
            f"- [{s.category.upper()}] {s.title}: {s.description}"
            + (f" (decayed score: {s.decayed_score:.2f})" if s.decayed_score is not None else "")
            for s in summary.signals
        ]
        playbook = PLAYBOOKS.get(summary.primary_playbook_key)
        playbook_angle = playbook.outreach_angle if playbook else "No specific angle"
        tier_label = URGENCY_TIERS.get(summary.urgency_tier, {}).get("label", summary.urgency_tier)

        prompt = f"""Company: {company.name}
Industry: {company.industry}
Employees: {company.employee_count}
Technologies: {', '.join(company.technologies or [])[:200]}
Funding Stage: {company.funding_stage}

Signal Analysis:
  Urgency Tier   : {tier_label}
  Signal Count   : {summary.signal_count}
  Stacking × {summary.stacking_multiplier:.2f} : {summary.raw_score} → {summary.final_score} (final stacked score)
  Primary Angle  : {playbook_angle}

Detected Buying Signals:
{chr(10).join(signal_texts) if signal_texts else '- None detected'}

Qualify this lead for Pioneers IT's IT services/staffing offering."""

        try:
            response = self._client.messages.create(
                model=settings.claude_model,
                max_tokens=256,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text.strip()
            import json
            json_match = re.search(r'\{.*\}', text, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except Exception as exc:
            logger.debug(f"[EnrichmentAgent] Claude qualify error: {exc}")

        return {
            "score": summary.final_score,
            "qualified": summary.final_score >= 50,
            "reason": f"Score-based qualification ({summary.urgency_tier} tier)",
        }

    @staticmethod
    def _extract_domain(website: str | None) -> str:
        """Extract bare domain from a website URL, e.g. https://www.example.com/path → example.com"""
        if not website:
            return ""
        from urllib.parse import urlparse
        try:
            parsed = urlparse(website if "://" in website else f"https://{website}")
            host = parsed.hostname or ""
            return host.removeprefix("www.")
        except Exception:
            return ""

    @staticmethod
    def _guess_domain(company_name: str) -> str:
        slug = re.sub(r'[^a-z0-9]', '', company_name.lower().replace(' ', ''))
        return f"{slug}.com" if slug else ""

    def close(self):
        self._apollo.close()
