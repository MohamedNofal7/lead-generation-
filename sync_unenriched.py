import pandas as pd
import sqlite3

df = pd.read_excel('Unenriched_AgriAqua_Companies.xlsx')
conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()

disqualified = df[df['Status'] == 'Disqualified']['name'].tolist()

before = cur.execute('SELECT COUNT(*) FROM companies').fetchone()[0]

for name in disqualified:
    cur.execute('DELETE FROM companies WHERE name = ?', (name,))

conn.commit()

after = cur.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
conn.close()

print(f'Before: {before}')
print(f'Deleted: {before - after}')
print(f'After: {after}')
print('Done!')
