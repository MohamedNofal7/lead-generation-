import sqlite3

conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()

cur.execute('SELECT COUNT(*) FROM contacts')
total = cur.fetchone()[0]
print(f'Total contacts: {total}')

cur.execute('''
    SELECT c.name, COUNT(ct.id) as contact_count
    FROM companies c
    JOIN contacts ct ON ct.company_id = c.id
    GROUP BY c.id
    ORDER BY contact_count DESC
    LIMIT 20
''')

print()
print('Top 20 companies by contacts found:')
for name, count in cur.fetchall():
    print(f'  {count} contacts — {name}')

conn.close()
