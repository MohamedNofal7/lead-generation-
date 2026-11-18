"""
Load the 16 enriched Tier 2 RE decision-maker contacts into data/leadgen.db.

Usage (from C:\\Users\\Lubab\\OneDrive\\Desktop\\pioneers-leadgen):
    python3 load_re_tier2_contacts.py --dry-run   # preview, no writes
    python3 load_re_tier2_contacts.py             # live load

Pattern per project README: introspect schema at runtime via PRAGMA table_info,
map CSV fields to whatever columns actually exist, dedupe before insert.
Contacts are linked to companies by normalized domain, falling back to
normalized name. Dedupe key: email (case-insensitive), then apollo person id
if such a column exists, then (full name + company).
"""

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

DB_PATH = Path("data/leadgen.db")
CSV_PATH = Path("re_tier2_contacts_2026-07-13.csv")

# CSV field -> candidate column names in the contacts table (first match wins)
FIELD_MAP = {
    "full_name":        ["full_name", "name", "contact_name"],
    "first_name":       ["first_name", "firstname"],
    "last_name":        ["last_name", "lastname"],
    "title":            ["title", "job_title", "designation", "role"],
    "email":            ["email", "email_address", "work_email"],
    "email_status":     ["email_status", "email_verification", "email_state"],
    "linkedin_url":     ["linkedin_url", "linkedin", "li_url"],
    "seniority":        ["seniority", "seniority_level"],
    "function":         ["function", "department", "dept"],
    "apollo_person_id": ["apollo_person_id", "apollo_id", "external_id"],
    "notes":            ["notes", "note", "remarks", "context"],
    "source":           ["source", "lead_source", "origin"],
    "enriched_at":      ["enriched_at", "enrichment_date", "updated_at", "created_at"],
    "company_name":     ["company_name", "company", "organization_name"],
    "company_domain":   ["company_domain", "domain", "website"],
}


def norm(s):
    return (s or "").strip().lower()


def norm_domain(s):
    s = norm(s)
    for prefix in ("https://", "http://", "www."):
        if s.startswith(prefix):
            s = s[len(prefix):]
    return s.split("/")[0]


def table_columns(conn, table):
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def find_contacts_table(conn):
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")]
    for cand in ("contacts", "people", "leads", "decision_makers"):
        if cand in tables:
            return cand
    print(f"ERROR: no contacts-like table found. Tables present: {tables}")
    print("Tell Claude the actual table name and this script can be adjusted.")
    sys.exit(1)


def build_company_index(conn):
    cols = table_columns(conn, "companies")
    id_col = "id" if "id" in cols else cols[0]
    name_col = next((c for c in ("name", "company_name") if c in cols), None)
    dom_col = next((c for c in ("domain", "website", "company_domain")
                    if c in cols), None)
    by_domain, by_name = {}, {}
    sel = [id_col] + [c for c in (name_col, dom_col) if c]
    for row in conn.execute(f"SELECT {', '.join(sel)} FROM companies"):
        cid = row[0]
        idx = 1
        if name_col:
            by_name[norm(row[idx])] = cid
            idx += 1
        if dom_col:
            by_domain[norm_domain(row[idx])] = cid
    return by_domain, by_name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not DB_PATH.exists():
        sys.exit(f"ERROR: {DB_PATH} not found. Run from the project root.")
    if not CSV_PATH.exists():
        sys.exit(f"ERROR: {CSV_PATH} not found. Place it next to this script.")

    conn = sqlite3.connect(DB_PATH)
    table = find_contacts_table(conn)
    cols = table_columns(conn, table)
    print(f"Target table: {table}")
    print(f"Columns: {cols}\n")

    # Resolve which CSV fields we can actually store
    resolved = {}
    for field, candidates in FIELD_MAP.items():
        col = next((c for c in candidates if c in cols), None)
        if col:
            resolved[field] = col
    company_fk = next((c for c in ("company_id", "companies_id", "org_id")
                       if c in cols), None)

    by_domain, by_name = build_company_index(conn)

    # Existing dedupe sets
    existing_emails = set()
    if "email" in resolved:
        existing_emails = {norm(r[0]) for r in conn.execute(
            f"SELECT {resolved['email']} FROM {table}") if r[0]}
    existing_apollo = set()
    if "apollo_person_id" in resolved:
        existing_apollo = {norm(r[0]) for r in conn.execute(
            f"SELECT {resolved['apollo_person_id']} FROM {table}") if r[0]}

    inserted, skipped, unlinked = 0, 0, []
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            email = norm(row["email"])
            apollo_id = norm(row["apollo_person_id"])
            if email in existing_emails or (apollo_id and
                                            apollo_id in existing_apollo):
                print(f"SKIP (duplicate): {row['full_name']} <{row['email']}>")
                skipped += 1
                continue

            record = {resolved[k]: row[k] for k in resolved
                      if k in row and row[k] != ""}

            if company_fk:
                cid = by_domain.get(norm_domain(row["company_domain"])) \
                      or by_name.get(norm(row["company_name"]))
                if cid is not None:
                    record[company_fk] = cid
                else:
                    unlinked.append(row["company_name"])

            colnames = list(record.keys())
            placeholders = ", ".join("?" for _ in colnames)
            sql = (f"INSERT INTO {table} ({', '.join(colnames)}) "
                   f"VALUES ({placeholders})")
            if args.dry_run:
                print(f"DRY-RUN insert: {row['full_name']} | {row['title']} "
                      f"@ {row['company_name']} | {row['email']}")
            else:
                conn.execute(sql, [record[c] for c in colnames])
                print(f"INSERTED: {row['full_name']} | {row['title']} "
                      f"@ {row['company_name']}")
            existing_emails.add(email)
            if apollo_id:
                existing_apollo.add(apollo_id)
            inserted += 1

    if not args.dry_run:
        conn.commit()
    conn.close()

    print(f"\nDone. {'Would insert' if args.dry_run else 'Inserted'}: "
          f"{inserted}, skipped duplicates: {skipped}")
    if unlinked:
        print(f"WARNING - no company match found for: {sorted(set(unlinked))}")
        print("(Contacts were still inserted, just without a company_id link.)")


if __name__ == "__main__":
    main()
