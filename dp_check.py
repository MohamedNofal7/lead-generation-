import sqlite3
conn = sqlite3.connect('data/leadgen.db')
q = "SELECT ct.full_name, ct.title, ct.email FROM contacts ct JOIN companies co ON co.id=ct.company_id WHERE co.name LIKE '%Dubai Properties%' AND ct.email IS NOT NULL"
rows = conn.execute(q).fetchall()
for r in rows:
    print(f"{r[0]} | {r[1]} | {r[2]}")
print(f"\nContacts with email: {len(rows)}")
conn.close()
