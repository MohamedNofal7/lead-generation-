import sqlite3

DB_PATH = "data/leadgen.db"

EXCLUDED_TITLES = [
    "ceo",
    "chief executive",
    "founder",
    "co-founder",
    "owner",
    "chairman",
    "president",
]

conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

print("=== PRAGMA table_info(contacts) ===")
cur.execute("PRAGMA table_info(contacts)")
for row in cur.fetchall():
    print(dict(row))
print()

# Pull all real-estate contacts; bucket them in Python
cur.execute("""
SELECT
    c.id,
    COALESCE(c.full_name, TRIM(COALESCE(c.first_name,'') || ' ' || COALESCE(c.last_name,''))) AS full_name,
    c.title,
    c.email,
    c.email_verified,
    co.name AS company_name
FROM contacts c
JOIN companies co ON c.company_id = co.id
WHERE co.sector = 'real_estate'
ORDER BY co.name, full_name
""")
all_rows = [dict(r) for r in cur.fetchall()]
conn.close()

def is_exec(title):
    t = (title or "").lower()
    return any(kw in t for kw in EXCLUDED_TITLES)

sendable, no_email, excluded = [], [], []
for r in all_rows:
    if is_exec(r["title"]):
        excluded.append(r)
    elif r["email"] and r["company_name"] != "Emaar":
        sendable.append(r)
    else:
        no_email.append(r)

print(f"SENDABLE  : {len(sendable)}")
print(f"NO-EMAIL  : {len(no_email)}")
print(f"EXCLUDED  : {len(excluded)}")
print()

print("=== SENDABLE ===")
for r in sendable:
    verified = "verified" if r["email_verified"] else "UNVERIFIED"
    print(
        f"  {r['id']:>6}  {r['full_name']:<30}  {(r['title'] or 'N/A'):<50}  "
        f"{r['company_name']:<35}  {r['email']:<40}  {verified}"
    )
