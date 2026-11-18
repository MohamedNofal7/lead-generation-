"""LinkedIn outreach agent — Stage 1 (manual sending, AI-drafted messages)."""
from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import anthropic
import pandas as pd
from config.settings import settings

logger = logging.getLogger(__name__)

DB_PATH = Path("data/leadgen.db")
MODEL = "claude-sonnet-4-6"
DAILY_CAP = 15
FIRST_DM_MAX_WORDS = 100
FOLLOWUP_1_DELAY_DAYS = 4
FOLLOWUP_2_DELAY_DAYS = 7

REFERENCE_CLIENTS = {
    "aquaculture": [
        ("TharawatSeas", "aquaculture and seafood distribution, 125 users on D365 F&O covering production and traceability"),
    ],
    "seafood": [
        ("TharawatSeas", "aquaculture and seafood distribution, 125 users on D365 F&O covering production and traceability"),
    ],
    "poultry": [
        ("Astra Farms", "poultry and farming, 60 users on D365 F&O covering production and maintenance"),
    ],
    "farming": [
        ("Astra Farms", "farming and food production, 60 users on D365 F&O"),
        ("Al-Jouf Agricultural Development", "farming with full D365 F&O stack"),
    ],
    "agriculture": [
        ("Astra Farms", "farming and food production, 60 users on D365 F&O"),
        ("Al-Jouf Agricultural Development", "agricultural production and distribution, D365 F&O with Van-Sales"),
        ("Jedaya Products Distribution", "agricultural products distribution, 50 users on D365 F&O"),
    ],
    "food": [
        ("Kwality Ice Cream", "food manufacturing and distribution, 230 users on D365 F&O with Van-Sales"),
        ("Al Watania for Industries", "food and beverages, D365 F&O with Van-Sales Add-on"),
        ("Chocoline", "food manufacturing on Dynamics AX"),
        ("Al Batinah Food", "food trading and distribution on D365 BC"),
    ],
    "beverage": [
        ("Kwality Ice Cream", "food and beverage distribution, 230 users on D365 F&O"),
        ("Al Watania for Industries", "food and beverages on D365 F&O"),
    ],
    "manufacturing": [
        ("Al Nafie Metal Industries", "metal fabrication, 60 users on D365 F&O full stack"),
        ("Paint Co", "paint and coating manufacturing on D365 F&O"),
        ("Kwality Ice Cream", "manufacturing at 230 users on D365 F&O"),
    ],
    "holding": [
        ("Bin Shihon Group", "1300 users on D365 F&O + CRM across holding, trading, real estate"),
        ("Al Mutlak Group", "90 users on D365 F&O across holding, trading, manufacturing"),
        ("Alrajhi Saudi Group", "50 users on D365 F&O across holding and contracting"),
    ],
    "trading": [
        ("Bin Shihon Group", "1300 users on D365 F&O + CRM"),
        ("Al Mutlak Group", "90 users on D365 F&O"),
    ],
    "retail": [
        ("Kwality Ice Cream", "trading, distribution, retail at 230 users on D365 F&O"),
    ],
}

SECTOR_SLUG_MAP: dict[str, list[str]] = {
    "agri_aqua": ["aquaculture", "agriculture", "farming"],
    "manufacturing": ["manufacturing"],
    "food": ["food", "beverage"],
}


def get_references_for_sector(sector: str | None) -> list[tuple[str, str]]:
    """Return relevant reference clients for a contact's sector.
    Matches sector keywords case-insensitively (substring match).
    Always appends UAE references. Deduplicates by client name.
    """
    matched: list[tuple[str, str]] = []
    seen: set[str] = set()
    if sector:
        sector_lc = sector.lower()
        keywords_to_search = SECTOR_SLUG_MAP.get(sector_lc, [sector_lc])
        for keyword in keywords_to_search:
            for dict_key, refs in REFERENCE_CLIENTS.items():
                if dict_key == keyword:
                    for client_name, scope in refs:
                        if client_name not in seen:
                            matched.append((client_name, scope))
                            seen.add(client_name)
    return matched


class LinkedInAgent:
    """Stage 1 LinkedIn outreach: select contacts, compose messages, manage state."""

    def __init__(self) -> None:
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    @staticmethod
    def _conn() -> sqlite3.Connection:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

    def get_eligible_contacts(self, limit: int = 15) -> list[sqlite3.Row]:
        """Select contacts ready for LinkedIn outreach, ranked by priority."""
        sql = """
            SELECT
                c.id AS contact_id,
                c.first_name,
                c.last_name,
                c.full_name,
                c.title,
                c.seniority,
                c.is_decision_maker,
                c.linkedin_url,
                c.personalisation_line,
                c.pain_point,
                c.reference_client,
                co.id AS company_id,
                co.name AS company_name,
                co.sector,
                co.industry,
                co.tech_stack,
                co.icp_score,
                co.signal_count,
                co.description AS company_description
            FROM contacts c
            JOIN companies co ON co.id = c.company_id
            LEFT JOIN linkedin_outreach lo ON lo.contact_id = c.id
            WHERE c.linkedin_url IS NOT NULL
              AND c.linkedin_url != ''
              AND co.sector IS NOT NULL
              AND lo.id IS NULL
            ORDER BY
                COALESCE(co.signal_count, 0) DESC,
                COALESCE(co.icp_score, 0) DESC,
                COALESCE(c.is_decision_maker, 0) DESC,
                CASE c.seniority
                    WHEN 'c_suite' THEN 5
                    WHEN 'vp' THEN 4
                    WHEN 'director' THEN 3
                    WHEN 'manager' THEN 2
                    ELSE 1
                END DESC,
                c.id ASC
            LIMIT ?
        """
        with self._conn() as conn:
            rows = conn.execute(sql, (limit,)).fetchall()
        logger.info("get_eligible_contacts: %d rows", len(rows))
        return rows

    def compose_messages(
        self,
        contact: sqlite3.Row,
        angle: str = "insight",
    ) -> dict[str, str]:
        """Draft LinkedIn outreach for one contact using Claude API.
        Returns dict with keys: connection_note, first_dm, followup_1, followup_2.
        """
        references = get_references_for_sector(contact["sector"])
        if references:
            ref_block_lines = [f"- {name}: {scope}" for name, scope in references]
            ref_block = "REFERENCE LIST (pick ONE):\n" + "\n".join(ref_block_lines)
        else:
            ref_block = "REFERENCE LIST: (none available — omit the reference sentence and produce a 3-sentence first_dm)"
        system_prompt = """You are drafting LinkedIn outreach for Lubab Musthafa, Sales Account Manager at Pioneers IT — a Microsoft Dynamics 365 Gold Partner serving UAE/MENA, specialized in ERP for agriculture, aquaculture, food manufacturing, and holding groups.

Your job is to draft a connection request note and three direct messages for a specific contact. Strict rules:

1. OPENER — EVERY first_dm MUST begin with "Dear Mr. [LastName]," or "Dear Ms. [LastName],". Fall back to "Dear [FirstName]," only if last name is missing or unclear. This is the first 3 words of Sentence 1. If your draft does not start with "Dear", rewrite Sentence 1 before returning. No exceptions.

2. NO SIGN-OFF: The message ends on the ask. No name, no company name at the end.

3. FIRST DM LENGTH: Target 80 words, hard cap 100 words.

4. ANGLE = INSIGHT: Open with one specific, recent, falsifiable fact about their company — a funding round, expansion, new facility, regulatory trigger (e.g. UAE 2026 e-invoicing mandate for finance contacts), leadership change, or job posting that reveals their tech stack. Never open with generic industry observations.

4a. STRUCTURE — The first_dm has EXACTLY 4 sentences in this order:

Sentence 1 — ACKNOWLEDGMENT: "Noticed you're heading [function/area] at [company name]" or a close variant. Show you looked at their profile. Do NOT lead with company news or industry observations.

Sentence 2 — PAIN: One short sentence in plain English about a common problem in their role. No jargon, no buzzwords, no industry-speak. Imagine how the contact would describe the problem to a peer over coffee.

Sentence 3 — REFERENCE: "We've done this for [reference client]" or "We built this for [reference client]." One sentence. Name the reference. No long product description.

Sentence 4 — ASK: "Would you be open for a quick chat/call to discuss?" or close variant. Soft and short. Use "chat/call" together — gives the contact flexibility to pick. Do NOT specify "15-minute call" — too formal for a first DM.

Count your sentences before returning. If more than 4, cut.

5. REFERENCE CLIENT — Use ONE client name from the "REFERENCE LIST" section of the user message. Pick the single best match — prioritise the client whose sector and operations most closely mirror this contact's company. Do NOT invent, substitute, or use a client name that is not in the REFERENCE LIST.

The SCOPE description for each reference client (what we did for them) is also LOCKED to the REFERENCE LIST. Use the scope text provided as the truthful summary of the engagement. You may paraphrase lightly for sentence flow, but you must NOT rewrite the scope to better fit the contact's role or company. If the scope says "agricultural products distribution, 50 users on D365 F&O", do not present it as a procurement system. The reference must reflect what we actually did for that client, not what would best resonate with the prospect.

If the REFERENCE LIST says "(none available — omit the reference sentence and produce a 3-sentence first_dm)", drop Sentence 3 entirely and produce a 3-sentence message (ACK → PAIN → ASK).

6. REFERENCE ACCURACY: The reference sentence must reflect what we actually did for that client, not what would best resonate with the prospect. Use the scope description from the REFERENCE LIST verbatim or paraphrased faithfully — do not reframe it to suit the contact's role. If the REFERENCE LIST says "(none available — omit the reference sentence and produce a 3-sentence first_dm)", drop Sentence 3 entirely and produce a 3-sentence message (ACK → PAIN → ASK).

7. ASK: One concrete next step. A 15-minute call, or a specific question they can answer in 1–2 lines. Never "let me know if interested" or "would love to connect.".

8. NO EMOJIS, NO BUZZWORDS: Avoid: synergy, leverage, cutting-edge, revolutionary, best-in-class, world-class. Plain professional English.

9. NO HARD SELL: This is a first touch. Building credibility outranks pitching the product.

CONNECTION NOTE: Leave as empty string "" unless there is a genuine warm hook (mutual connection, shared event, direct referral). No-note connection requests convert better on cold outreach.

FIRST_DM: Sent immediately after the contact accepts the connection request. Target 80 words, hard cap 100. Apply all 8 rules above. End on the ask.

FOLLOWUP_1: Sent 4 days after first_dm if no reply. Target 50 words. Lightly reference the first message. Add one new piece of value — a relevant case study insight, a regulatory deadline, or a peer comparison. End with a new, lower-friction ask.

FOLLOWUP_2: Sent 7 days after followup_1 if no reply. Target 40 words. Honest, low-pressure close. Acknowledge that timing may not be right. Offer a graceful exit: "If not the right moment, no problem — happy to reach out in 6 months if more useful.".

OUTPUT FORMAT: Return ONLY valid JSON, no markdown code fences, no prose before or after. Schema:
{
  "connection_note": "",
  "first_dm": "...",
  "followup_1": "...",
  "followup_2": "..."
}"""
        user_prompt = f"""Draft LinkedIn outreach for this contact.

CONTACT:
- Name: {contact["full_name"]}
- First name: {contact["first_name"]}
- Last name: {contact["last_name"]}
- Title: {contact["title"]}
- Seniority: {contact["seniority"]}

SIGNALS & TECH:
- Incumbent ERP / tech stack: {contact["tech_stack"]}
- Buying signal count: {contact["signal_count"]}
- ICP fit score: {contact["icp_score"]}

PHASE 1 RESEARCH (already generated for this contact — use as input, do not regenerate):
- Personalisation line: {contact["personalisation_line"]}
- Pain point: {contact["pain_point"]}
- Reference client (already matched): {contact["reference_client"]}

{ref_block}

TASK:
Draft the connection_note, first_dm, followup_1, and followup_2 for this contact, following the system rules. Use the PHASE 1 RESEARCH above as your starting material — do not contradict it. Return only the JSON."""
        response = self._client.messages.create(
            model=MODEL,
            max_tokens=1200,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        raw = response.content[0].text.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1]
            raw = raw.rsplit("```", 1)[0].strip()
        return json.loads(raw)

    def queue_for_send(
        self,
        contacts: list[sqlite3.Row],
        angle: str = "insight",
    ) -> int:
        """Compose messages for each contact and insert into linkedin_outreach.

        Returns the count of rows successfully queued. Skips contacts where
        compose returned an error, and skips contacts already in the table
        (UNIQUE constraint on contact_id).
        """
        queued_count = 0
        for i, contact in enumerate(contacts, start=1):
            logger.info(
                "queue_for_send %d/%d: %s at %s",
                i, len(contacts),
                contact["full_name"],
                contact["company_name"],
            )
            result = self.compose_messages(contact, angle=angle)
            if "_error" in result:
                logger.warning(
                    "Skipping contact %d (%s): compose error: %s",
                    contact["contact_id"],
                    contact["full_name"],
                    result["_error"],
                )
                continue
            try:
                with self._conn() as conn:
                    conn.execute(
                        """
                        INSERT INTO linkedin_outreach (
                            contact_id, company_id, linkedin_url, angle,
                            connection_note, first_dm, followup_1, followup_2,
                            status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'queued')
                        """,
                        (
                            contact["contact_id"],
                            contact["company_id"],
                            contact["linkedin_url"],
                            angle,
                            result.get("connection_note", ""),
                            result.get("first_dm", ""),
                            result.get("followup_1", ""),
                            result.get("followup_2", ""),
                        ))
                    conn.commit()
                queued_count += 1
            except sqlite3.IntegrityError:
                logger.warning(
                    "Contact %d (%s) already in linkedin_outreach, skipping",
                    contact["contact_id"],
                    contact["full_name"],
                )
        return queued_count

    def mark_sent(self, outreach_id: int) -> bool:
        """Mark a queued outreach as request_sent. Returns True if updated."""
        sql = """
            UPDATE linkedin_outreach
            SET status = 'request_sent',
                request_sent_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'queued'
        """
        with self._conn() as conn:
            cur = conn.execute(sql, (outreach_id,))
            conn.commit()
            return cur.rowcount > 0

    def mark_accepted(self, outreach_id: int) -> bool:
        """Mark a sent request as accepted. The first DM is now ready to send.
        Returns True if updated.
        """
        sql = """
            UPDATE linkedin_outreach
            SET status = 'accepted',
                accepted_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'request_sent'
        """
        with self._conn() as conn:
            cur = conn.execute(sql, (outreach_id,))
            conn.commit()
            return cur.rowcount > 0

    def mark_first_dm_sent(self, outreach_id: int) -> bool:
        """Mark an accepted contact's first DM as sent."""
        sql = """
            UPDATE linkedin_outreach
            SET status = 'dm_sent',
                first_dm_sent_at = CURRENT_TIMESTAMP,
                next_action = 'followup_1',
                next_action_due = datetime('now', '+4 days'),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'accepted'
        """
        with self._conn() as conn:
            cur = conn.execute(sql, (outreach_id,))
            conn.commit()
            return cur.rowcount > 0

    def log_reply(
        self,
        outreach_id: int,
        classification: str,
        excerpt: str = "",
    ) -> bool:
        """Log a reply on an outreach row. Stops the sequence and sets next_action.
        classification: one of interested|not_interested|ooo|wrong_person|
                        referral|meeting_request|objection|unsubscribe
        Returns True if updated.
        """
        valid_classifications = {
            "interested",
            "not_interested",
            "ooo",
            "wrong_person",
            "referral",
            "meeting_request",
            "objection",
            "unsubscribe",
        }
        if classification not in valid_classifications:
            raise ValueError(
                f"Invalid classification {classification!r}. "
                f"Must be one of: {sorted(valid_classifications)}"
            )
        next_action_map = {
            "interested": "draft_reply",
            "meeting_request": "book_meeting",
            "objection": "draft_thoughtful_response",
            "referral": "reach_out_to_referred_contact",
            "ooo": "repoke_after_return",
            "wrong_person": "find_right_contact",
            "not_interested": None,
            "unsubscribe": None,
        }
        next_action = next_action_map[classification]
        sql = """
            UPDATE linkedin_outreach
            SET status = 'replied',
                replied_at = CURRENT_TIMESTAMP,
                reply_classification = ?,
                reply_excerpt = ?,
                next_action = ?,
                next_action_due = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND status NOT IN ('replied', 'meeting_booked', 'dead')
        """
        with self._conn() as conn:
            cur = conn.execute(
                sql,
                (classification, excerpt, next_action, outreach_id),
            )
            conn.commit()
            updated = cur.rowcount > 0
            if updated:
                row = conn.execute(
                    "SELECT contact_id, company_id FROM linkedin_outreach WHERE id = ?",
                    (outreach_id,),
                ).fetchone()
                if row:
                    self._convert_lead_to_opportunity(conn, row["contact_id"], row["company_id"])
            return updated

    @staticmethod
    def _convert_lead_to_opportunity(conn: sqlite3.Connection, contact_id, company_id) -> None:
        """A LinkedIn contact replied — promote their lead to CONVERTED (opportunity
        stage) so it surfaces in the pipeline. Creates a lead if one doesn't already
        exist for this contact/company, since most outreach contacts aren't linked
        back to a leads row today."""
        lead_id = None
        if contact_id:
            row = conn.execute(
                "SELECT id FROM leads WHERE contact_id = ? LIMIT 1", (contact_id,)
            ).fetchone()
            lead_id = row["id"] if row else None
        if not lead_id and company_id:
            row = conn.execute(
                "SELECT id FROM leads WHERE company_id = ? LIMIT 1", (company_id,)
            ).fetchone()
            lead_id = row["id"] if row else None

        today = datetime.utcnow().date().isoformat()
        event_note = f"Converted to opportunity: contact replied via LinkedIn on {today}."

        if lead_id:
            existing = conn.execute(
                "SELECT contact_id, notes FROM leads WHERE id = ?", (lead_id,)
            ).fetchone()
            merged_notes = (
                f"{existing['notes']}\n{event_note}"
                if existing and existing["notes"] else event_note
            )
            if existing and not existing["contact_id"] and contact_id:
                conn.execute(
                    "UPDATE leads SET status = 'CONVERTED', contact_id = ?, notes = ?, "
                    "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (contact_id, merged_notes, lead_id),
                )
            else:
                conn.execute(
                    "UPDATE leads SET status = 'CONVERTED', notes = ?, "
                    "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (merged_notes, lead_id),
                )
        elif company_id:
            conn.execute(
                """
                INSERT INTO leads
                    (company_id, contact_id, status, source, notes, created_at, updated_at)
                VALUES
                    (?, ?, 'CONVERTED', 'reply_conversion', ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """,
                (company_id, contact_id, event_note),
            )
        conn.commit()

    def get_daily_status(self) -> dict:
        """Return a snapshot of the LinkedIn outreach pipeline.
        Counts by status, follow-ups due today, replies awaiting action,
        and a 30-day reply breakdown by classification.
        """
        with self._conn() as conn:
            status_rows = conn.execute("""
                SELECT status, COUNT(*) as cnt
                FROM linkedin_outreach
                GROUP BY status
            """).fetchall()
            status_counts = {row["status"]: row["cnt"] for row in status_rows}
        with self._conn() as conn:
            today_row = conn.execute("""
                SELECT COUNT(*) as cnt
                FROM linkedin_outreach
                WHERE date(request_sent_at) = date('now')
            """).fetchone()
            requests_sent_today = today_row["cnt"] if today_row else 0
        with self._conn() as conn:
            due_rows = conn.execute("""
                SELECT next_action, COUNT(*) as cnt
                FROM linkedin_outreach
                WHERE next_action_due IS NOT NULL
                  AND date(next_action_due) <= date('now')
                  AND status NOT IN ('replied', 'meeting_booked', 'dead')
                GROUP BY next_action
            """).fetchall()
            followups_due_today = {row["next_action"]: row["cnt"] for row in due_rows}
        with self._conn() as conn:
            awaiting_row = conn.execute("""
                SELECT COUNT(*) as cnt
                FROM linkedin_outreach
                WHERE status = 'replied'
                  AND next_action IS NOT NULL
            """).fetchone()
            replies_awaiting_action = awaiting_row["cnt"] if awaiting_row else 0
            breakdown_rows = conn.execute("""
                SELECT reply_classification, COUNT(*) as cnt
                FROM linkedin_outreach
                WHERE reply_classification IS NOT NULL
                  AND date(replied_at) >= date('now', '-30 days')
                GROUP BY reply_classification
            """).fetchall()
            reply_breakdown_30d = {row["reply_classification"]: row["cnt"] for row in breakdown_rows}
        return {
            "status_counts": status_counts,
            "requests_sent_today": requests_sent_today,
            "daily_cap": DAILY_CAP,
            "remaining_today": DAILY_CAP - requests_sent_today,
            "followups_due_today": followups_due_today,
            "replies_awaiting_action": replies_awaiting_action,
            "reply_breakdown_30d": reply_breakdown_30d,
        }

    def export_daily_send_list(self, filepath: str = "LinkedIn_Daily_Send.xlsx") -> int:
        """Export today's queued rows to an Excel file for the operator.
        Returns the number of rows exported.
        """
        sql = """
            SELECT
                lo.id,
                c.full_name AS contact_name,
                c.title,
                co.name AS company,
                lo.linkedin_url,
                lo.connection_note,
                lo.first_dm,
                lo.followup_1,
                lo.followup_2,
                lo.status
            FROM linkedin_outreach lo
            JOIN contacts c ON c.id = lo.contact_id
            JOIN companies co ON co.id = lo.company_id
            WHERE lo.status = 'queued'
            ORDER BY lo.id ASC
        """
        with self._conn() as conn:
            rows = conn.execute(sql).fetchall()

        df = pd.DataFrame(
            [dict(row) for row in rows],
            columns=[
                "id",
                "contact_name",
                "title",
                "company",
                "linkedin_url",
                "connection_note",
                "first_dm",
                "followup_1",
                "followup_2",
                "status",
            ],
        )
        df.to_excel(filepath, index=False, engine="openpyxl")
        logger.info("Exported %d rows to %s", len(df), filepath)
        return len(df)
