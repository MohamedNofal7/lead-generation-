import sqlite3, json
conn = sqlite3.connect('data/leadgen.db')
rows = conn.execute('''
    SELECT co.name, ct.full_name, ct.title, ct.email
    FROM contacts ct
    JOIN companies co ON co.id = ct.company_id
    WHERE co.sector = 'real_estate' AND ct.email IS NOT NULL
    ORDER BY co.name
''').fetchall()
for company, name, title, email in rows:
    print(f"{company} | {name} | {title} | {email}")
print(f"TOTAL: {len(rows)}")
conn.close()
