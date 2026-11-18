import sqlite3
conn = sqlite3.connect('data/leadgen.db')
ids = [634, 624, 700, 739, 741]
for cid in ids:
    co = conn.execute("SELECT id, name, domain FROM companies WHERE id=?", (cid,)).fetchone()
    print(f"{co[0]} | {co[1]} | {co[2] or 'NO DOMAIN'}")
conn.close()
