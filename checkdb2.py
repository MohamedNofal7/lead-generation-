import sqlite3
conn = sqlite3.connect('data/leadgen.db')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cur.fetchall()
print('Tables:', tables)
cur.execute('SELECT COUNT(*) FROM companies')
print('Companies:', cur.fetchone()[0])
conn.close()
