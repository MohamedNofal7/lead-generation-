import sqlite3
import pandas as pd
from datetime import datetime
from pathlib import Path

XLSX_PATH = Path(__file__).parent / "Manual_Research_Targets.xlsx"
DB_PATH = Path(__file__).parent / "data" / "leadgen.db"


def clean(value):
    if pd.isna(value):
        return None
    s = str(value).strip()
    return None if s in ("-", "") else s


def main():
    df = pd.read_excel(XLSX_PATH, sheet_name=0, dtype=str)
    df.columns = [c.strip() for c in df.columns]

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    added = 0

    for _, row in df.iterrows():
        contact_name = clean(row.get("Contact name"))
        if not contact_name:
            continue

        company_name = clean(row.get("name"))
        website = clean(row.get("website"))
        city = clean(row.get("city"))
        title = clean(row.get("Title"))
        email = clean(row.get("Email"))
        phone = clean(row.get("Phone"))

        # Skip if contact with same email already exists
        if email:
            cur.execute("SELECT id FROM contacts WHERE email = ?", (email,))
            if cur.fetchone():
                continue

        # Find or create company
        cur.execute("SELECT id FROM companies WHERE name = ?", (company_name,))
        result = cur.fetchone()
        if result:
            company_id = result[0]
        else:
            cur.execute(
                """INSERT INTO companies (name, website, city, sector, country, technologies, raw_data, icp_score, signal_count, created_at, updated_at)
                   VALUES (?, ?, ?, 'agri_aqua', 'UAE', '[]', '{}', 0, 0, ?, ?)""",
                (company_name, website, city, now, now),
            )
            company_id = cur.lastrowid

        # Split name into first / last
        parts = contact_name.split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else None

        cur.execute(
            """INSERT INTO contacts (company_id, full_name, first_name, last_name, title, email, phone, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (company_id, contact_name, first_name, last_name, title, email, phone, now, now),
        )
        print(f"Added: {contact_name} ({title}) at {company_name}")
        added += 1

    conn.commit()
    conn.close()
    print(f"\nDone. {added} contact(s) added.")


if __name__ == "__main__":
    main()
