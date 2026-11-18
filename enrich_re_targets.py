import sqlite3
from enrichment.apollo_client import ApolloClient

TARGETS = [
    (628, 'Danube Properties'),
    (684, 'Ellington Properties Development LLC'),
    (654, 'Arada'),
    (669, 'Reportage Properties LLC'),
    (676, 'Eagle Hills UAE'),
    (680, 'Wynn Al Marjan Island'),
    (696, 'ORO24 Developments'),
    (702, 'Imtiaz Developments'),
    (701, 'Nshama'),
    (685, 'Meraas'),
    (688, 'Aldar Estates'),
    (690, 'Select Group UAE'),
    (648, 'Tiger Group'),
]

apollo = ApolloClient()
conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()

total_saved = 0
print(f"\nEnriching {len(TARGETS)} real estate companies via Apollo contacts search...\n")

for company_id, company_name in TARGETS:
    contacts = apollo.get_decision_makers(company_name)
    saved = skipped = 0
    for c in contacts:
        if not c.email:
            continue
        exists = cur.execute(
            "SELECT id FROM contacts WHERE email=? OR (apollo_id IS NOT NULL AND apollo_id=?)",
            (c.email, c.apollo_id or '')
        ).fetchone()
        if exists:
            skipped += 1
            continue
        cur.execute("""
            INSERT INTO contacts
              (company_id, first_name, last_name, full_name, title, email,
               email_verified, linkedin_url, seniority, department, apollo_id, is_decision_maker)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,1)
        """, (
            company_id, c.first_name, c.last_name, c.full_name, c.title, c.email,
            1 if c.email_verified else 0, c.linkedin_url, c.seniority, c.department, c.apollo_id
        ))
        saved += 1

    conn.commit()
    total_saved += saved
    print(f"  {company_name[:36]:36} | fetched={len(contacts):2} | saved={saved} | skipped={skipped}")
    for c in contacts:
        if c.email:
            print(f"    {c.full_name[:28]:28} | {(c.title or '')[:34]:34} | {c.email}")

conn.close()
apollo.close()
print(f"\nDone. Total new contacts saved: {total_saved}")
