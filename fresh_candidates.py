import sqlite3
conn = sqlite3.connect('data/leadgen.db')
q = """
SELECT co.name, ct.full_name, ct.title, ct.email
FROM contacts ct
JOIN companies co ON co.id = ct.company_id
WHERE co.sector = 'real_estate'
AND ct.email IS NOT NULL AND ct.email != ''
AND ct.id NOT IN (SELECT contact_id FROM outreach_log WHERE contact_id IS NOT NULL)
AND ct.id NOT IN (SELECT contact_id FROM linkedin_outreach WHERE contact_id IS NOT NULL)
AND (ct.title LIKE '%CFO%' OR ct.title LIKE '%Financ%' OR ct.title LIKE '%IT %' OR ct.title LIKE '%CIO%' OR ct.title LIKE '%Information Techn%' OR ct.title LIKE '%ERP%' OR ct.title LIKE '%Operation%')
AND ct.title NOT LIKE '%CEO%'
ORDER BY co.name, ct.title
"""
rows = conn.execute(q).fetchall()
for r in rows:
    print(f"{r[0][:22]:22} | {r[1][:20]:20} | {r[2][:28]:28} | {r[3]}")
print(f"\nCandidates (finance/IT/ops, no CEO, uncontacted): {len(rows)}")
conn.close()
