import sqlite3
conn = sqlite3.connect('data/leadgen.db')
q = """SELECT co.name, ct.full_name, ct.title, ct.email
FROM contacts ct
JOIN companies co ON co.id = ct.company_id
WHERE co.sector = 'real_estate'
AND ct.email IS NOT NULL
AND ct.id NOT IN (SELECT contact_id FROM linkedin_outreach WHERE contact_id IS NOT NULL)
ORDER BY co.name
LIMIT 15"""
for row in conn.execute(q).fetchall():
    print(' | '.join(str(x) for x in row))
conn.close()
