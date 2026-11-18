import sqlite3

conn = sqlite3.connect("data/leadgen.db")
cur = conn.cursor()

count = cur.execute("SELECT COUNT(*) FROM companies WHERE sector='real_estate'").fetchone()[0]
print(f"RE total: {count}")
print(f"Equals 135: {count == 135}")

rows = cur.execute(
    "SELECT name, COUNT(*) as n FROM companies WHERE sector='real_estate' GROUP BY name HAVING n > 1 ORDER BY n DESC"
).fetchall()

if rows:
    print(f"\nDuplicate names ({len(rows)} distinct names with duplicates):")
    for name, n in rows:
        print(f"  {n}x  {name}")
else:
    print("\nNo duplicate names found.")

conn.close()
