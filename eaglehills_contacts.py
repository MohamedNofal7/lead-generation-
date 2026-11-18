import sqlite3
conn = sqlite3.connect('data/leadgen.db')
q = "SELECT full_name, title, email FROM contacts ct JOIN companies co ON co.id=ct.company_id WHERE co.name LIKE '%Eagle Hills%' AND ct.email IS NOT NULL"
for r in conn.execute(q).fetchall():
    print(f"{r[0]} | {r[1]} | {r[2]}")
conn.close()
