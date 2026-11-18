import sqlite3
conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()
cur.execute("PRAGMA table_info(companies)")
rows = cur.fetchall()
for row in rows:
    print(row)
conn.close()
