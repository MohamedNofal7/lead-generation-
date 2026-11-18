import sqlite3
conn = sqlite3.connect('data/leadgen.db')
q = "SELECT full_name, title, email FROM contacts ct JOIN companies co ON co.id=ct.company_id WHERE co.name='Nshama' AND ct.title LIKE '%Senior Director%'"
for r in conn.execute(q).fetchall():
    print(f"{r[0]} | {r[1]} | {r[2]}")
conn.close()
