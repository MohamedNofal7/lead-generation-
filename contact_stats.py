import sqlite3

conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()

cur.execute('SELECT COUNT(*) FROM contacts')
total = cur.fetchone()[0]

cur.execute("SELECT COUNT(*) FROM contacts WHERE email IS NOT NULL AND email != ''")
with_email = cur.fetchone()[0]

cur.execute('SELECT COUNT(DISTINCT company_id) FROM contacts')
companies = cur.fetchone()[0]

print(f'Total contacts: {total}')
print(f'Contacts with email: {with_email}')
print(f'Companies with contacts: {companies}')

conn.close()
