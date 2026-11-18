import sqlite3
conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()
before = cur.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
cur.execute('''
    DELETE FROM companies
    WHERE id NOT IN (
        SELECT MIN(id) FROM companies GROUP BY name
    )
''')
conn.commit()
after = cur.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
conn.close()
print(f'Before: {before}')
print(f'Deleted: {before - after}')
print(f'After: {after}')
print('Done! All duplicates removed.')
