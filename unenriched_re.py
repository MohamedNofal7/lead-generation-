import sqlite3
conn = sqlite3.connect('data/leadgen.db')
q = """SELECT co.id, co.name, co.domain
FROM companies co
WHERE co.sector = 'real_estate'
AND co.id NOT IN (SELECT DISTINCT company_id FROM contacts
WHERE company_id IS NOT NULL AND email IS NOT NULL AND email != '')
ORDER BY co.name"""
rows = conn.execute(q).fetchall()
for r in rows:
    print(f"{r[0]:5} | {r[1][:34]:34} | {r[2] or 'NO DOMAIN'}")
print(f"\nUnenriched RE companies: {len(rows)}")
conn.close()
