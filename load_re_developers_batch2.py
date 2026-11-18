#!/usr/bin/env python3
"""
load_re_developers_batch2.py
Adds 36 UAE real-estate developers (sector=real_estate, tier=1) to companies table.
Name-based dedup: skips any company whose normalized name already exists.
Idempotent and safe to re-run. No Apollo calls, no cost.
Run from project root:  python3 load_re_developers_batch2.py
"""
import sqlite3, json
from datetime import datetime, timezone

DB_PATH = "data/leadgen.db"
_RECORDS_JSON = r"""[{"name": "Imkan", "apollo_name": "IMKAN Properties", "domain": "imkan.ae", "city": "Abu Dhabi", "revenue": "", "founded_year": 2017, "linkedin_url": "http://www.linkedin.com/company/imkan-properties", "apollo_id": "5b1460e3a6da98dce2eae194", "tier": 1}, {"name": "Alef Group", "apollo_name": "Alef Group", "domain": "alefgroup.ae", "city": "Sharjah", "revenue": "653M", "founded_year": 2013, "linkedin_url": "http://www.linkedin.com/company/alef-group", "apollo_id": "5569b5ae7369642541be7f00", "tier": 1}, {"name": "MAG Lifestyle Development", "apollo_name": "MAG Lifestyle Development", "domain": "mag.global", "city": "Dubai", "revenue": "4.4M", "founded_year": 2003, "linkedin_url": "http://www.linkedin.com/company/mag-pd", "apollo_id": "56d3acfef3e5bb23a2000acc", "tier": 1}, {"name": "Nshama", "apollo_name": "NSHAMA", "domain": "nshama.ae", "city": "Dubai", "revenue": "28.8M", "founded_year": 2014, "linkedin_url": "http://www.linkedin.com/company/nshama", "apollo_id": "5569d921736964258958a800", "tier": 1}, {"name": "Imtiaz Developments", "apollo_name": "Imtiaz Developments", "domain": "imtiaz.ae", "city": "Dubai", "revenue": "", "founded_year": null, "linkedin_url": "http://www.linkedin.com/company/imtiaz-developments", "apollo_id": "63d5c19a9ee39200010b44ab", "tier": 1}, {"name": "Pantheon Development", "apollo_name": "Pantheon Development", "domain": "pantheondevelopment.ae", "city": "Dubai", "revenue": "", "founded_year": 2017, "linkedin_url": "http://www.linkedin.com/company/pered", "apollo_id": "5da2e0e543321a0001b19342", "tier": 1}, {"name": "Majid Al Futtaim Properties", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Meydan", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Modon", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "RAK Properties", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Azizi Developments", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Seven Tides", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Expo City Development", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Union Properties", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Al Barari", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Iman Developers", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Object 1", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "London Gate", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Prescott Development", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Peace Homes Development", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Acube Developments", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Aark Developers", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Beyond Developments", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Dugasta Properties", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "HRE Development", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Marquis", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Radiant Real Estate", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Taraf", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Royal Development Company", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "ORA Developers", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "SAAS Properties", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Ohana Development", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Marjan", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Dubai South Properties", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "Prestige One Developments", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}, {"name": "AG Properties", "apollo_name": "", "domain": "", "city": "", "revenue": "", "founded_year": null, "linkedin_url": "", "apollo_id": "", "tier": 1}]"""
RECORDS = json.loads(_RECORDS_JSON)


def norm(s):
    s = (s or "").lower().strip()
    for suf in [" properties"," development"," developments"," developers"," realty",
                " group"," holding"," lifestyle development"," real estate"," company",
                " pjsc"," llc"," fze"," l.l.c"]:
        s = s.replace(suf, "")
    return s.strip()


def main():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # Build set of existing normalized names for dedup
    cur.execute("SELECT name FROM companies")
    existing = {norm(row[0]) for row in cur.fetchall()}

    inserted, skipped = 0, 0
    skipped_names = []
    for c in RECORDS:
        nn = norm(c["name"])
        # dedup by apollo_id first if present
        if c.get("apollo_id"):
            cur.execute("SELECT 1 FROM companies WHERE apollo_id = ?", (c["apollo_id"],))
            if cur.fetchone():
                skipped += 1; skipped_names.append(c["name"]); continue
        # then dedup by normalized name
        if nn in existing:
            skipped += 1; skipped_names.append(c["name"]); continue

        raw = json.dumps({"tier": c.get("tier"), "source": "user_list_re_developers_2026",
                          "apollo_name": c.get("apollo_name") or None})
        cur.execute(
            """INSERT INTO companies
               (name, domain, website, sector, country, city, revenue,
                founded_year, linkedin_url, apollo_id, raw_data, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (c.get("name"), c.get("domain") or None, None, "real_estate", "UAE",
             c.get("city") or None, c.get("revenue") or None, c.get("founded_year"),
             c.get("linkedin_url") or None, c.get("apollo_id") or None, raw, now, now),
        )
        existing.add(nn)
        inserted += 1

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM companies WHERE sector = 'real_estate'")
    total_re = cur.fetchone()[0]
    conn.close()

    print(f"Inserted: {inserted}")
    print(f"Skipped (already present): {skipped}")
    if skipped_names:
        print("  Skipped names:", ", ".join(skipped_names))
    print(f"Total real_estate companies now in DB: {total_re}")


if __name__ == "__main__":
    main()
