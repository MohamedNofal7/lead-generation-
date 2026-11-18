import sqlite3
import datetime

conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()

# Find company — try full name first, then partial
cur.execute("SELECT id, name FROM companies WHERE name LIKE '%Arabian Farms%'")
company = cur.fetchone()

print(f"Company found: {company}")

if not company:
    print("Company not found!")
    conn.close()
    raise SystemExit(1)

company_id = company[0]
now = datetime.datetime.now().isoformat()

contacts = [
    {
        "full_name": "Muhammed Obaid",
        "first_name": "Muhammed",
        "last_name": "Obaid",
        "title": "Group CFO",
        "email": "Muhammed.obaid@arabianfarms.com",
        "phone": "",
    },
    {
        "full_name": "Mohd Aijaz",
        "first_name": "Mohd",
        "last_name": "Aijaz",
        "title": "Finance Manager",
        "email": "mohd.aijaz@arabianfarms.com",
        "phone": "",
    },
]

for c in contacts:
    cur.execute("SELECT id FROM contacts WHERE email = ?", (c["email"],))
    if cur.fetchone():
        print(f"Skipped (email exists): {c['full_name']} <{c['email']}>")
        continue

    cur.execute(
        """
        INSERT INTO contacts
            (company_id, full_name, first_name, last_name, title, email, phone, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            company_id,
            c["full_name"],
            c["first_name"],
            c["last_name"],
            c["title"],
            c["email"],
            c["phone"],
            now,
            now,
        ),
    )
    print(f"Added: {c['full_name']} | {c['title']} | {c['email']}")

conn.commit()
conn.close()
