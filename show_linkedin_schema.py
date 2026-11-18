import sqlite3
conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()
# find tables that look like linkedin/outreach/queue
tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print("TABLES:", tables)
for t in tables:
    if any(k in t.lower() for k in ['linkedin','outreach','queue','message','sequence']):
        print(f"\n--- {t} ---")
        for col in cur.execute(f"PRAGMA table_info({t})").fetchall():
            print(f"  {col[1]} {col[2]}")
conn.close()
