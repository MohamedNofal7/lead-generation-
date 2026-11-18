"""
Research Agent — generates personalised outreach copy for contacts.
Queries contacts with emails, calls Claude to produce per-contact lines,
and saves results back to the contacts table.
"""
import json
from loguru import logger
import anthropic
from sqlalchemy import text

from config.settings import settings
from config.signal_playbooks import PLAYBOOKS
from database.db import get_db_session


PIONEERS_CLIENTS = """
Aquaculture: Tharawat Seas
Agriculture: Astra Farms, Watania Agriculture, JADCO, Jedaya Agriculture
Manufacturing: Kwality Ice Cream, Al Nafie Metal, Chocoline
Real Estate: California Resorts, Zamil Real Estate
Food: Radwa Food
"""

SYSTEM_PROMPT = """You are a B2B sales researcher for Pioneers IT, a Microsoft Dynamics 365 ERP partner in UAE. Generate sales personalisation for a prospect contact. Respond ONLY with a valid JSON object containing exactly these 3 fields, nothing else:
{"personalisation_line": "one sentence max 20 words referencing something specific about the company", "pain_point": "one sentence identifying the most likely operational pain point", "reference_client": "single most relevant Pioneers IT client name only"}
If a buying signal outreach angle is provided, use it to shape the personalisation_line and pain_point."""


class ResearchAgent:
    def __init__(self):
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    def run(self, limit: int = 20) -> dict:
        logger.info(f"[ResearchAgent] Processing up to {limit} contacts")

        db = get_db_session()
        try:
            rows = db.execute(
                text(
                    f"""
                    SELECT contacts.id, contacts.full_name, contacts.title,
                           contacts.email, contacts.seniority, contacts.department,
                           companies.name AS company_name, companies.sector,
                           companies.website, companies.description,
                           leads.urgency_tier, leads.primary_playbook_key
                    FROM contacts
                    JOIN companies ON companies.id = contacts.company_id
                    LEFT JOIN leads ON leads.company_id = companies.id
                    WHERE contacts.email IS NOT NULL AND contacts.email != ''
                      AND (contacts.personalisation_line IS NULL OR contacts.personalisation_line = '')
                    GROUP BY contacts.id
                    LIMIT {limit}
                    """
                )
            ).fetchall()
        finally:
            db.close()

        processed = 0
        for row in rows:
            try:
                result = self._generate_copy(row)
                self._save(row[0], result)
                processed += 1
            except Exception as exc:
                logger.error(f"[ResearchAgent] contact_id={row[0]} error: {exc}")

        logger.info(f"[ResearchAgent] Processed {processed} contacts")
        return {"processed": processed}

    def research_single(self, contact_id: int) -> dict:
        db = get_db_session()
        try:
            rows = db.execute(
                text(
                    f"""
                    SELECT contacts.id, contacts.full_name, contacts.title,
                           contacts.email, contacts.seniority, contacts.department,
                           companies.name AS company_name, companies.sector,
                           companies.website, companies.description,
                           leads.urgency_tier, leads.primary_playbook_key
                    FROM contacts
                    JOIN companies ON companies.id = contacts.company_id
                    LEFT JOIN leads ON leads.company_id = companies.id
                    WHERE contacts.id = {contact_id}
                    LIMIT 1
                    """
                )
            ).fetchall()
        finally:
            db.close()

        if not rows:
            return {}
        result = self._generate_copy(rows[0])
        self._save(contact_id, result)
        return result

    def _generate_copy(self, row) -> dict:
        (contact_id, full_name, title, email, seniority, department,
         company_name, sector, website, description,
         urgency_tier, primary_playbook_key) = row

        playbook = PLAYBOOKS.get(primary_playbook_key or "")
        signal_angle = playbook.outreach_angle if playbook else None

        prompt = f"""Company: {company_name}
Sector: {sector or 'N/A'}
Website: {website or 'N/A'}
Contact: {full_name or 'Unknown'}, {title or 'N/A'}
Urgency Tier: {urgency_tier or 'N/A'}
{"Buying Signal Angle: " + signal_angle if signal_angle else ""}
Reference clients by sector - Aquaculture: Tharawat Seas | Agriculture: Astra Farms, Watania Agriculture, JADCO, Jedaya Agriculture | Manufacturing: Kwality Ice Cream, Al Nafie Metal, Chocoline | Food: Radwa Food | Real Estate: California Resorts, Zamil Real Estate

Generate the JSON now."""

        response = self._client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.content[0].text

        print(f"[ResearchAgent] contact_id={contact_id} raw Claude response:\n{raw}\n")

        # Strip markdown code fences if present
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("```", 2)[1]
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]
            cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            logger.error(f"[ResearchAgent] contact_id={contact_id} JSON parse failed: {exc} | raw: {repr(raw)}")
            raise

    def _save(self, contact_id: int, result: dict) -> None:
        db = get_db_session()
        try:
            db.execute(
                text(
                    """
                    UPDATE contacts
                    SET personalisation_line = :pl,
                        pain_point           = :pp,
                        reference_client     = :rc
                    WHERE id = :id
                    """
                ),
                {
                    "pl": result.get("personalisation_line", ""),
                    "pp": result.get("pain_point", ""),
                    "rc": result.get("reference_client", ""),
                    "id": contact_id,
                },
            )

            db.commit()
        finally:
            db.close()
