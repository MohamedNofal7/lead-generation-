import pandas as pd
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

CSV_PATH = "uae_agri_aqua.csv"
DB_PATH = "data/leadgen.db"

NEW_COLUMNS = [
    ("tech_stack",    "TEXT"),
    ("tech_finance",  "TEXT"),
    ("tech_hr",       "TEXT"),
    ("tech_sales",    "TEXT"),
]


def add_missing_columns(cur):
    cur.execute("PRAGMA table_info(companies)")
    existing = {row[1] for row in cur.fetchall()}
    for col, col_type in NEW_COLUMNS:
        if col not in existing:
            cur.execute(f"ALTER TABLE companies ADD COLUMN {col} {col_type}")
            print(f"Added column: {col}")


def main():
    csv_path = Path(CSV_PATH)
    if not csv_path.exists():
        print(f"ERROR: {CSV_PATH} not found. Place the file in the project root and re-run.")
        sys.exit(1)

    df = pd.read_csv(csv_path, dtype=str)
    print(f"Read {len(df)} rows from {CSV_PATH}")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    add_missing_columns(cur)
    conn.commit()

    existing_names = {
        r[0].strip().lower()
        for r in cur.execute("SELECT name FROM companies WHERE name IS NOT NULL").fetchall()
    }
    existing_domains = {
        r[0].strip().lower()
        for r in cur.execute("SELECT domain FROM companies WHERE domain IS NOT NULL AND domain != ''").fetchall()
    }

    now = datetime.now(timezone.utc).isoformat(sep=" ", timespec="seconds")
    inserted = 0
    skipped = 0

    for _, row in df.iterrows():
        name = str(row.get("business_name", "") or "").strip()
        domain = str(row.get("business_domain", "") or "").strip() or None

        if not name or name.lower() in existing_names:
            skipped += 1
            continue

        if domain and domain.lower() in existing_domains:
            skipped += 1
            continue

        try:
            cur.execute(
                """
                INSERT INTO companies (
                    name, website, domain, description,
                    employee_range, revenue, city, country,
                    sector, industry,
                    tech_stack, tech_finance, tech_hr, tech_sales,
                    technologies, raw_data, icp_score, signal_count,
                    created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?,
                    ?, ?, ?, ?,
                    '[]', '{}', 0, 0,
                    ?, ?
                )
                """,
                (
                    name,
                    str(row.get("business_website",              "") or "").strip() or None,
                    domain,
                    str(row.get("business_business_description", "") or "").strip() or None,
                    str(row.get("business_number_of_employees_range", "") or "").strip() or None,
                    str(row.get("business_yearly_revenue_range", "") or "").strip() or None,
                    str(row.get("business_city_name",            "") or "").strip() or None,
                    "UAE",
                    "agri_aqua",
                    "agriculture",
                    str(row.get("tech_full_tech_stack",          "") or "").strip() or None,
                    str(row.get("tech_finance_and_accounting",   "") or "").strip() or None,
                    str(row.get("tech_hr",                       "") or "").strip() or None,
                    str(row.get("tech_sales",                    "") or "").strip() or None,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            skipped += 1
            continue

        existing_names.add(name.lower())
        if domain:
            existing_domains.add(domain.lower())
        inserted += 1

    conn.commit()
    conn.close()

    print(f"Done — inserted: {inserted}, skipped (duplicates): {skipped}")


if __name__ == "__main__":
    main()
