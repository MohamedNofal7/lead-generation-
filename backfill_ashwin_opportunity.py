"""
Backfill: convert Ashwin Vijay's (Eagle Hills UAE) existing reply into an Opportunity.

His reply was logged directly by reply_ashwin.py (raw UPDATE on outreach_log),
which bypassed the /outreach/update route -- so it never triggered the new
auto-convert-on-reply logic that's now wired into the dashboard. This script
applies the same conversion logic to that one historical record.

Idempotent: safe to run more than once. Skips if already CONVERTED.
Run from project root: python backfill_ashwin_opportunity.py
"""
import sqlite3
from datetime import datetime

DB_PATH = "data/leadgen.db"


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    contact = cur.execute(
        "SELECT id, company_id, full_name FROM contacts WHERE email = ?",
        ("av@eaglehills.com",),
    ).fetchone()
    if not contact:
        print("Skipped: contact av@eaglehills.com not found.")
        conn.close()
        return

    contact_id = contact["id"]
    company_id = contact["company_id"]

    lead = cur.execute(
        "SELECT id, status, contact_id, notes FROM leads WHERE contact_id = ? LIMIT 1",
        (contact_id,),
    ).fetchone()
    if not lead:
        lead = cur.execute(
            "SELECT id, status, contact_id, notes FROM leads WHERE company_id = ? LIMIT 1",
            (company_id,),
        ).fetchone()

    if lead and lead["status"] == "CONVERTED":
        print(f"Skipped: lead {lead['id']} for {contact['full_name']} is already CONVERTED.")
        conn.close()
        return

    today = datetime.utcnow().date().isoformat()
    now_dt = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    note = (
        f"Converted to opportunity: contact replied via email on {today} "
        f"(backfilled from reply_ashwin.py). Note: this was a soft no -- "
        f"'no current requirement, said will keep posted' -- nurture follow-up "
        f"already scheduled in outreach_log. Flag as low-confidence opportunity "
        f"until re-engaged."
    )

    if lead:
        merged_notes = f"{lead['notes']}\n{note}" if lead["notes"] else note
        set_parts = ["status = 'CONVERTED'", "updated_at = ?", "notes = ?"]
        params = [now_dt, merged_notes]
        if not lead["contact_id"]:
            set_parts.append("contact_id = ?")
            params.append(contact_id)
        params.append(lead["id"])
        cur.execute(f"UPDATE leads SET {', '.join(set_parts)} WHERE id = ?", params)
        conn.commit()
        print(f"Updated: lead {lead['id']} ({contact['full_name']} / Eagle Hills UAE) -> CONVERTED.")
    else:
        cur.execute(
            """INSERT INTO leads (company_id, contact_id, status, source, notes, created_at, updated_at)
               VALUES (?, ?, 'CONVERTED', 'reply_conversion', ?, ?, ?)""",
            (company_id, contact_id, note, now_dt, now_dt),
        )
        conn.commit()
        print(f"Inserted new CONVERTED lead for {contact['full_name']} / Eagle Hills UAE (id={cur.lastrowid}).")

    total_converted = cur.execute("SELECT COUNT(*) FROM leads WHERE status='CONVERTED'").fetchone()[0]
    print(f"Total CONVERTED leads now: {total_converted}")
    conn.close()


if __name__ == "__main__":
    main()
