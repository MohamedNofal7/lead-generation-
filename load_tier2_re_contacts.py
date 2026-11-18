#!/usr/bin/env python3
"""
load_tier2_re_contacts.py
Inserts the 18 enriched decision-maker contacts captured from the Tier 2
Dubai developer batch (Jul 2026 Apollo run, 21 credits) into leadgen.db.

All 18 were matched by Apollo with email_status = verified.

DOMAIN MISMATCH NOTE (important for linking):
  - LEOS International: company domain is leosdevelopments.com, but all four
    contacts send on leosuk.com (UK parent entity). Linked BY COMPANY NAME.
  - Bassel Daly (Mira): sends on miragroup.ae, not miradevelopments.ae
    (multi-entity group). Linked BY COMPANY NAME.
  Each contact stores its own contact_email_domain so the mismatch is
  recorded in the data rather than hidden by the join.

Usage (from project root):
    python3 load_tier2_re_contacts.py --dry-run
    python3 load_tier2_re_contacts.py

Safe to re-run: dedupes on apollo_person_id, then email.
Introspects the contacts table at runtime; creates it if absent.
"""
import sqlite3, sys, re, json
from datetime import datetime, timezone

DB_PATH = "data/leadgen.db"

# (apollo_id, first, last, title, email, contact_email_domain,
#  company_name, company_domain, link_by, seniority, department, linkedin, signal)
CONTACTS = [
    # --- LEOS International: link by NAME, email domain differs from company domain ---
    ("64a3ff506525ea00018cb01f", "Umair", "Ashraf", "Group Chief Financial Officer",
     "umair@leosuk.com", "leosuk.com", "LEOS International", "leosdevelopments.com", "name",
     "c_suite", "finance", "http://www.linkedin.com/in/umair-ashraf-81099814",
     "Group CFO since Mar 2024. Ex-Group CFO Samana Group, ex-Director Finance MEA at AMS, PwC-trained. Economic buyer."),
    ("69b78e4ff4beaa00010dfdfe", "Saleem", "Shahzad", "Director of Finance",
     "saleem@leosuk.com", "leosuk.com", "LEOS International", "leosdevelopments.com", "name",
     "director", "finance", "http://www.linkedin.com/in/saleemshahzad",
     "Director of Finance since Sep 2023, ACCA. Previously Finance Manager at The Heart of Europe (Kleindienst) - cross-account familiarity."),
    ("677bceed33951d0001363295", "Nasir", "Majeed", "Information Technology Manager",
     "nasir@leosuk.com", "leosuk.com", "LEOS International", "leosdevelopments.com", "name",
     "manager", "information_technology", "http://www.linkedin.com/in/nasir-m-71000622",
     "STRONGEST TECHNICAL FIT. Headline names ERP, CRM, Azure, Intune, cloud security, IT budgets. 10+ yrs UAE real estate IT."),
    ("66f112744867df00014dc0fe", "Mark", "Gaskin", "Chief Operating Officer - Middle East & Asia",
     "mark.gaskin@leosuk.com", "leosuk.com", "LEOS International", "leosdevelopments.com", "name",
     "c_suite", "operations", "http://www.linkedin.com/in/mark-gaskin-24299930",
     "COO ME&Asia since Oct 2023, internal promotion from Business Director. Construction PM background."),

    # --- NABNI Developments ---
    ("5f5f274f422c5c00017134f6", "Qaiyum", "Engineer", "Chief Financial Officer",
     "qaiyum@nabnidevelopments.com", "nabnidevelopments.com", "NABNI Developments", "nabnidevelopments.com", "domain",
     "c_suite", "finance", "http://www.linkedin.com/in/qaiyum-engineer-86ab1b65",
     "HOT TRIGGER: started Dec 2025 (7 months in). Ex-Dubai Holding FP&A, 15 yrs Wasl Group treasury. Institutional CFO at a 54-person developer."),
    ("66ed4204a36aa50001b78ee5", "Ismail", "Hameed", "Information Technology Manager",
     "ismail@nabnidevelopments.com", "nabnidevelopments.com", "NABNI Developments", "nabnidevelopments.com", "domain",
     "manager", "information_technology", "http://www.linkedin.com/in/ismail-hameed",
     "IT Manager since Aug 2022. Previously IT Manager at Lamborghini Abu Dhabi & Dubai (12 yrs)."),

    # --- Kleindienst Group ---
    ("54a449d7746869320952e13b", "Manmeet", "Jagada", "Financial Controller",
     "manmeet.jagada@kleindienst.ae", "kleindienst.ae", "Kleindienst Group", "kleindienst.ae", "domain",
     "manager", "finance", "http://www.linkedin.com/in/manmeet-jagada-98581461",
     "TRIGGER: started Oct 2025 (9 months in). CA, ex-FIVE Holdings senior finance, Crowe UAE audit."),
    ("54a3339c7468693318b1845b", "Uday", "Menon", "Group Information Technology Director",
     "uday.menon@kleindienst.ae", "kleindienst.ae", "Kleindienst Group", "kleindienst.ae", "domain",
     "director", "information_technology", "http://www.linkedin.com/in/uday-kumar-balan-menon-4513009a",
     "Group IT Director since Jun 2023. Ex-GM IT at Sobha Realty, ex-Director IT RSA Logistics. Senior technical buyer."),

    # --- AMIS Development ---
    ("54a2ebfb74686930c2593a47", "Sohan", "Podutwar", "Group Chief Financial Officer",
     "sohan@amisdevelopment.com", "amisdevelopment.com", "AMIS Development", "amisdevelopment.com", "domain",
     "c_suite", "finance", "http://www.linkedin.com/in/sohancfo",
     "HOT: joined Feb 2025 from DAMAC Group (Director Corp Finance & Treasury). AMIS headcount +5.4x over 24 months off base of 24."),
    ("64d5f8159e8c3e000131ba8c", "Tarun", "Agarwal", "Assistant Finance Manager - CFO Office",
     "tarun@amisdevelopment.com", "amisdevelopment.com", "AMIS Development", "amisdevelopment.com", "domain",
     "manager", "finance", "http://www.linkedin.com/in/tarun-agarwal-0b344425b",
     "CFO Office, Finance & Strategy, since Jul 2025. CA. Likely evaluator/influencer under Sohan."),

    # --- Mira Developments (Bassel links by NAME: miragroup.ae) ---
    ("68e4ea682b3bac000160cb24", "Timur", "Mamaikhan", "Founder",
     "timur@miradevelopments.ae", "miradevelopments.ae", "Mira Developments", "miradevelopments.ae", "domain",
     "founder", "executive", "http://www.linkedin.com/in/timur-mamaikhan-2a995a209",
     "Founder. Company founded 2023, 160 staff, ~$9.6M revenue, headcount +34% 12mo. No finance or IT titles exist in Apollo - back office is thin vs the announced $15B project."),
    ("62d012f4b0ddbc0001ab00e4", "Bassel", "Daly", "Investment Director",
     "bassel.d@miragroup.ae", "miragroup.ae", "Mira Developments", "miradevelopments.ae", "name",
     "director", "finance", "http://www.linkedin.com/in/bassel-daly",
     "Investment Director since Dec 2024. Email on miragroup.ae confirms multi-entity structure - consolidation angle. Ex-wealth management, Noor Bank, CBD."),
    ("66f78252d4ed0f00019f9892", "Ayman", "Abdelaziz", "Director Sales Operations",
     "ayman.a@miradevelopments.ae", "miradevelopments.ae", "Mira Developments", "miradevelopments.ae", "domain",
     "director", "sales_operations", "http://www.linkedin.com/in/ayman-abdelaziz-59286772",
     "Sales Ops Director since Apr 2024. Ex-Dubai Holding RE, Meraas, Dubai Properties. Owns the sales-to-finance handoff process."),

    # --- Single-contact accounts ---
    ("642e9103d5c70a000184b7af", "Muhammad Tahir", "Javed", "Head of Finance",
     "tahir@avelon.ae", "avelon.ae", "Avelon Developments", "avelon.ae", "domain",
     "head", "finance", "http://www.linkedin.com/in/muhammad-tahir-javed-8ba65a71",
     "Head of Finance since Dec 2024. Previously Deputy CFO at Gulf Land Property Developers (also on our Tier 2 watchlist). ACCA, MBA, 17 yrs real estate. NOTE: avelon.ae is a catchall domain."),
    ("6154ca3c24b7f90001a59ab9", "Umid", "Bazarov", "Chief Operating Officer",
     "umid@atara.ae", "atara.ae", "Atara Development", "atara.ae", "domain",
     "c_suite", "operations", "http://www.linkedin.com/in/umid-bazarov-5b644999",
     "COO since Jul 2025. Atara headcount +22x over 24 months (base 25) - fastest relative growth in this batch. Sales background, not finance."),
    ("5fd0718ddba0b20001fc5df9", "Jigar", "Patel", "General Manager",
     "jigar@vincitorerealty.com", "vincitorerealty.com", "Vincitore Realty", "vincitorerealty.com", "domain",
     "manager", "operations", "http://www.linkedin.com/in/jigar-patel-a7ba7b4b",
     "GM since 2013, 20 yrs with the Vincitore group. Deep tenure - gatekeeper and likely internal champion route."),
    ("6199b7b9802d8a00012de846", "Rushikesh", "Ghodke", "Manager CRM & Operations",
     "rushikesh@condordevelopers.com", "condordevelopers.com", "Condor Group", "condordevelopers.com", "domain",
     "manager", "operations", "http://www.linkedin.com/in/rushikesh-ghodke-726297122",
     "CRM & Ops Manager since Sep 2025. Ex-DAMAC client relations. Only Apollo contact at Condor - group likely indexed under a separate contracting domain."),
    ("65198fec3fc44a00019e9aa8", "Mohammad", "Saqib", "Information Technology Executive",
     "m.saqib@fakhruddinproperties.com", "fakhruddinproperties.com", "Fakhruddin Properties", "fakhruddinproperties.com", "domain",
     "executive", "information_technology", "http://www.linkedin.com/in/mohammad-saqib-397b23197",
     "IT Support/Executive. 200-person group across development, FM and brokerage. Entry point rather than decision maker."),
]

SOURCE = "apollo_2026-07_tier2_re"

def norm_domain(d):
    if not d: return ""
    d = d.strip().lower()
    d = re.sub(r"^https?://", "", d)
    d = re.sub(r"^www\.", "", d)
    return d.rstrip("/")

def norm_name(n):
    n = (n or "").lower()
    for s in (" pjsc", " llc", " ltd", " group", " properties", " property",
              " developments", " development", " developers", " real estate",
              " realty", " holding", " holdings", " international"):
        n = n.replace(s, "")
    return re.sub(r"[^a-z0-9]", "", n)

def main():
    dry_run = "--dry-run" in sys.argv
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    # --- contacts table: introspect or create ---
    info = cur.execute("PRAGMA table_info(contacts)").fetchall()
    if not info:
        print("contacts table not found - creating it")
        if not dry_run:
            cur.execute("""
                CREATE TABLE contacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    company_id INTEGER,
                    apollo_person_id TEXT UNIQUE,
                    first_name TEXT, last_name TEXT, title TEXT,
                    email TEXT, email_status TEXT, contact_email_domain TEXT,
                    seniority TEXT, department TEXT, linkedin_url TEXT,
                    notes TEXT, enriched INTEGER DEFAULT 0,
                    source TEXT, created_at TEXT
                )""")
            con.commit()
        info = cur.execute("PRAGMA table_info(contacts)").fetchall()
        if not info and dry_run:
            print("  (dry run: table would be created; skipping insert simulation)")
            con.close(); return

    cols = {c["name"] for c in info}
    notnull = [c["name"] for c in info
               if c["notnull"] and c["dflt_value"] is None and not c["pk"]]

    def pick(*c): return next((x for x in c if x in cols), None)
    col_apollo  = pick("apollo_person_id", "apollo_id", "person_id")
    col_first   = pick("first_name", "firstname")
    col_last    = pick("last_name", "lastname")
    col_title   = pick("title", "job_title")
    col_email   = pick("email", "work_email")
    col_estat   = pick("email_status")
    col_edom    = pick("contact_email_domain", "email_domain")
    col_senior  = pick("seniority", "level")
    col_dept    = pick("department", "function")
    col_li      = pick("linkedin_url", "linkedin")
    col_notes   = pick("notes", "signal", "description")
    col_enrich  = pick("enriched", "is_enriched")
    col_source  = pick("source", "lead_source")
    col_created = pick("created_at", "created")
    col_compid  = pick("company_id", "companies_id")

    if not col_email:
        sys.exit(f"ERROR: no email column in contacts. Columns: {sorted(cols)}")

    # --- company lookup for FK resolution ---
    cinfo = cur.execute("PRAGMA table_info(companies)").fetchall()
    ccols = {c["name"] for c in cinfo}
    cname = "name" if "name" in ccols else "company_name"
    cdom  = "domain" if "domain" in ccols else ("website" if "website" in ccols else None)

    by_domain, by_name = {}, {}
    sel = ["id", cname] + ([cdom] if cdom else [])
    for r in cur.execute(f"SELECT {', '.join(sel)} FROM companies"):
        by_name[norm_name(r[cname])] = r["id"]
        if cdom and r[cdom]:
            by_domain[norm_domain(r[cdom])] = r["id"]

    existing_apollo, existing_email = set(), set()
    q = [c for c in (col_apollo, col_email) if c]
    for r in cur.execute(f"SELECT {', '.join(q)} FROM contacts"):
        if col_apollo and r[col_apollo]: existing_apollo.add(r[col_apollo])
        if r[col_email]: existing_email.add(r[col_email].lower())

    now = datetime.now(timezone.utc).isoformat()
    inserted, dupes, unlinked = [], [], []

    for (aid, fn, ln, title, email, edom, coname, codom, link_by,
         seniority, dept, li, signal) in CONTACTS:

        if (col_apollo and aid in existing_apollo) or email.lower() in existing_email:
            dupes.append(f"{fn} {ln}"); continue

        # link: by company NAME where the email domain diverges, else by domain
        cid = by_name.get(norm_name(coname)) if link_by == "name" \
              else by_domain.get(norm_domain(codom))
        if cid is None:  # fall back to the other key rather than orphaning
            cid = by_domain.get(norm_domain(codom)) or by_name.get(norm_name(coname))
        if cid is None:
            unlinked.append(f"{fn} {ln} ({coname})")

        row = {}
        if col_compid and cid: row[col_compid] = cid
        if col_apollo:  row[col_apollo] = aid
        if col_first:   row[col_first] = fn
        if col_last:    row[col_last] = ln
        if col_title:   row[col_title] = title
        row[col_email] = email
        if col_estat:   row[col_estat] = "verified"
        if col_edom:    row[col_edom] = edom
        if col_senior:  row[col_senior] = seniority
        if col_dept:    row[col_dept] = dept
        if col_li:      row[col_li] = li
        if col_notes:   row[col_notes] = signal
        if col_enrich:  row[col_enrich] = 1
        if col_source:  row[col_source] = SOURCE
        if col_created: row[col_created] = now

        missing = [c for c in notnull if c not in row]
        if missing:
            print(f"  SKIP {fn} {ln}: unmapped NOT NULL columns: {missing}")
            continue

        if not dry_run:
            k = list(row)
            cur.execute(
                f"INSERT INTO contacts ({', '.join(k)}) VALUES ({', '.join('?'*len(k))})",
                [row[x] for x in k])
        inserted.append(f"{fn} {ln} - {coname}")
        if col_apollo: existing_apollo.add(aid)
        existing_email.add(email.lower())

    if not dry_run:
        con.commit()
    con.close()

    print(f"\n{'DRY RUN - ' if dry_run else ''}Tier 2 RE contact load complete")
    print(f"  Inserted: {len(inserted)}")
    for n in inserted: print(f"    + {n}")
    if dupes:
        print(f"  Skipped (already present): {len(dupes)}")
        for n in dupes: print(f"    = {n}")
    if unlinked:
        print(f"  WARNING - no company_id match, inserted unlinked: {len(unlinked)}")
        for n in unlinked: print(f"    ! {n}")

if __name__ == "__main__":
    main()
