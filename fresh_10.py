import sqlite3
conn = sqlite3.connect('data/leadgen.db')
q = """SELECT co.name, ct.full_name, ct.title, ct.email
FROM contacts ct
JOIN companies co ON co.id = ct.company_id
WHERE co.sector = 'real_estate'
AND ct.email IS NOT NULL AND ct.email != ''
AND ct.id NOT IN (SELECT contact_id FROM outreach_log WHERE contact_id IS NOT NULL)
AND ct.id NOT IN (SELECT contact_id FROM linkedin_outreach WHERE contact_id IS NOT NULL)
ORDER BY co.name
LIMIT 10"""
rows = conn.execute(q).fetchall()
for r in rows:
    print(f"{r[0][:24]:24} | {r[1][:20]:20} | {r[2][:26]:26} | {r[3]}")
print(f"\nReturned: {len(rows)}")
conn.close()
