import pandas as pd
import sqlite3

df = pd.read_excel('UAE_Companies_Qualification.xlsx')
conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()

updated = 0
deleted = 0
kept = 0

for _, row in df.iterrows():
    company_id = int(row['id'])
    name = str(row['name'])
    qualification = str(row['qualification']).lower().strip()

    if qualification == 'disqualified':
        cur.execute('DELETE FROM companies WHERE id = ?', (company_id,))
        deleted += 1
    else:
        cur.execute('UPDATE companies SET name = ? WHERE id = ?', (name, company_id))
        updated += 1
        kept += 1

conn.commit()

total = cur.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
conn.close()

print(f'Updated names: {updated}')
print(f'Deleted disqualified: {deleted}')
print(f'Remaining companies: {total}')
print('Sync complete!')
