#!/usr/bin/env python3
"""
load_tier2_re_developers.py
Inserts 21 net-new Tier 2 (mid-size/emerging) Dubai real estate developers
into the companies table of data/leadgen.db.

Sourced via web research (Jul 2026), deduplicated against the existing
85-company RE set and the 55-name curated add-list. No Apollo credits used.

Usage (from project root C:\\Users\\Lubab\\OneDrive\\Desktop\\pioneers-leadgen):
    python3 load_tier2_re_developers.py            # loads 14 verified-domain companies
    python3 load_tier2_re_developers.py --all      # also loads the 7 verify_before_load ones
    python3 load_tier2_re_developers.py --dry-run  # report only, no writes

Safe to re-run: dedupes on normalized domain, then normalized name.
Introspects the companies table schema at runtime and only writes to
columns that actually exist — no hardcoded schema assumptions.
"""
import sqlite3, sys, re, json
from datetime import datetime, timezone

DB_PATH = "data/leadgen.db"

# domain_status: "verified" = confirmed against official site; "verify" = best-inference, check before outreach
COMPANIES = [
    ("LEOS Developments", "leosdevelopments.com", "verified", "Dubai",
     "Revenue forecast >AED 1.3B; 8 projects; DLD Developer #1494; Greenwood Royal AED 5B+ master community w/ Dubai Holding; COO ME&Asia Mark Gaskin"),
    ("NABNI Developments", "nabnidevelopments.com", "verified", "Dubai - Business Bay",
     "Avenue Residences 4-8 Al Furjan; Waldorf Astoria Residences Business Bay; expanding land bank; Emirati developer"),
    ("Vincitore Realty", "vincitorerealty.com", "verified", "Dubai - Arjan",
     "AED 5B portfolio; delivered Dubai's first wellness residential (Benessere); 7 projects incl Aqua Flora Q2-2028, Wellness Estate Q1-2030"),
    ("ANAX Developments", "anaxdevelopments.com", "verified", "Dubai - Business Bay",
     "1M+ sq ft across Business Bay/Al Furjan/Dubai Islands; RE arm of ANAX Holding (multi-entity group) - F&O consolidation angle"),
    ("H&H Development", "h-h.ae", "verified", "Dubai",
     "Ultra-luxury boutique; Four Seasons partnership + upcoming Aman/Janu/Baccarat; Eden House portfolio; developer+investor+asset manager"),
    ("Mira Developments", "miradevelopments.ae", "verified", "Dubai",
     "Announced $15B small-city project AbuDhabi-Dubai corridor (14k apts, 1.7k villas); branded residences Bentley/Trussardi/ETRO/Elie Saab; intl projects Georgia+Switzerland"),
    ("Kleindienst Group", "kleindienst.ae", "verified", "Dubai - World Islands",
     "The Heart of Europe 6-island flagship; diversified: development+construction+hospitality+brokerage; largest European developer in UAE"),
    ("TownX Real Estate Development", "townx.com", "verified", "Dubai - JVC",
     "Founded 2017; delivered 1,567 apartments / 1M+ sq ft; 5 active projects; LUMA series"),
    ("Meteora Developers", "meteoradevelopers.com", "verified", "Dubai - JVC/Liwan",
     "4+ projects; East Crest handover underway; new launches Vivanti + Viani; expanding into Liwan"),
    ("AMIS Development", "amisdevelopment.com", "verified", "Dubai",
     "Boutique luxury; 4 active projects; NOTE: sibling entity amisproperties.com exists - confirm DLD-registered entity before outreach"),
    ("Condor Group", "condordevelopers.com", "verified", "Dubai",
     "40yr group, 400+ projects ME&Asia; 5th residential launch (Golf Links 18, Dubai Sports City); dual developer+contracting entity - strong F&O story"),
    ("Fakhruddin Properties", "fakhruddinproperties.com", "verified", "Dubai",
     "Part of Fakhruddin Holdings (est 1963); 4 active projects; carbon-neutral positioning; ranked #19 in 2025 top-20"),
    ("Avelon Developments", "avelon.ae", "verified", "Dubai - JVC",
     "Boutique design-led apartments; active content marketing"),
    ("Atara Development", "atara.ae", "verified", "Dubai",
     "Boutique; upcoming projects Pearl Jumeirah / Dubai Islands / Al Marjan corridors"),
    ("LIV Developers", "livdevelopers.com", "verify", "Dubai - Marina",
     "4 active projects; Marina-focused. Domain unverified - confirm before outreach"),
    ("LMD", "lmd.com.eg", "verify", "Dubai (Egypt HQ)",
     "Egyptian developer, 4 Dubai projects. UAE entity domain needs confirmation"),
    ("HMB Homes", "hmbhomes.com", "verify", "Dubai",
     "4 active projects per Serava directory. Domain unverified"),
    ("AYS Developers", "aysdevelopers.com", "verify", "Dubai",
     "Ranked #18 in 2025 top-20; 3-7 projects per directories. Domain unverified"),
    ("Sol Properties", "solproperties.com", "verify", "Dubai",
     "Bhatia Group developer arm; Ellington Sol JV registered at DLD. Domain unverified"),
    ("Gulf Land Property Developers", "glpd.ae", "verify", "Dubai",
     "Listed in 2025 tier-2 rankings (21-60 band). Domain unverified"),
    ("Lootah Real Estate Development", "lootahrealestate.com", "verify", "Dubai",
     "Emirati family group developer arm; 2025 tier-2 rankings. Domain unverified"),
]

SECTOR = "real_estate"
TIER = 2
SOURCE = "web_research_2026-07"

def norm_domain(d):
    if not d: return ""
    d = d.strip().lower()
    d = re.sub(r"^https?://", "", d)
    d = re.sub(r"^www\.", "", d)
    return d.rstrip("/")

def norm_name(n):
    n = n.lower()
    for suffix in (" pjsc", " llc", " ltd", " group", " properties", " property",
                   " developments", " development", " developers", " real estate",
                   " realty", " holding", " holdings"):
        n = n.replace(suffix, "")
    return re.sub(r"[^a-z0-9]", "", n)

def main():
    include_unverified = "--all" in sys.argv
    dry_run = "--dry-run" in sys.argv

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    cols_info = cur.execute("PRAGMA table_info(companies)").fetchall()
    if not cols_info:
        sys.exit("ERROR: companies table not found. Run from the project root.")
    cols = {c["name"] for c in cols_info}
    notnull_no_default = [c["name"] for c in cols_info
                          if c["notnull"] and c["dflt_value"] is None and not c["pk"]]

    def pick(*candidates):
        return next((c for c in candidates if c in cols), None)

    col_name    = pick("name", "company_name")
    col_domain  = pick("domain", "website", "primary_domain")
    col_sector  = pick("sector", "industry", "vertical")
    col_tier    = pick("tier", "tier_level", "priority_tier")
    col_loc     = pick("location", "hq_location", "city", "headquarters")
    col_country = pick("country",)
    col_notes   = pick("notes", "key_signal", "signal", "description")
    col_source  = pick("source", "lead_source", "origin")
    col_status  = pick("status", "stage")
    col_created = pick("created_at", "created", "added_at")
    col_raw     = pick("raw_data", "raw", "meta")

    if not col_name:
        sys.exit(f"ERROR: no name column found. Columns: {sorted(cols)}")

    # Existing keys for dedup
    existing_domains, existing_names = set(), set()
    sel = [col_name] + ([col_domain] if col_domain else [])
    for r in cur.execute(f"SELECT {', '.join(sel)} FROM companies"):
        existing_names.add(norm_name(r[col_name] or ""))
        if col_domain and r[col_domain]:
            existing_domains.add(norm_domain(r[col_domain]))

    now = datetime.now(timezone.utc).isoformat()
    inserted, skipped_dupe, skipped_unverified = [], [], []

    for name, domain, status, loc, signal in COMPANIES:
        if status == "verify" and not include_unverified:
            skipped_unverified.append(name); continue
        nd, nn = norm_domain(domain), norm_name(name)
        if nd in existing_domains or nn in existing_names:
            skipped_dupe.append(name); continue

        row = {col_name: name}
        if col_domain:  row[col_domain] = nd
        if col_sector:  row[col_sector] = SECTOR
        if col_tier:    row[col_tier] = TIER
        if col_loc:     row[col_loc] = loc
        if col_country: row[col_country] = "United Arab Emirates"
        if col_notes:   row[col_notes] = signal
        if col_source:  row[col_source] = SOURCE
        if col_status:  row[col_status] = "new"
        if col_created: row[col_created] = now
        if col_raw:     row[col_raw] = json.dumps(
            {"domain_status": status, "signal": signal, "sourced": SOURCE})

        missing = [c for c in notnull_no_default if c not in row]
        if missing:
            print(f"  SKIP {name}: NOT NULL columns unmapped: {missing}")
            continue

        if not dry_run:
            keys = list(row)
            cur.execute(
                f"INSERT INTO companies ({', '.join(keys)}) VALUES ({', '.join('?'*len(keys))})",
                [row[k] for k in keys])
        inserted.append(name)
        existing_domains.add(nd); existing_names.add(nn)

    if not dry_run:
        con.commit()
    con.close()

    print(f"\n{'DRY RUN - ' if dry_run else ''}Tier 2 RE developer load complete")
    print(f"  Inserted:            {len(inserted)}")
    for n in inserted: print(f"    + {n}")
    print(f"  Skipped (duplicate): {len(skipped_dupe)}")
    for n in skipped_dupe: print(f"    = {n}")
    if skipped_unverified:
        print(f"  Skipped (unverified domain, use --all to include): {len(skipped_unverified)}")
        for n in skipped_unverified: print(f"    ? {n}")

if __name__ == "__main__":
    main()
