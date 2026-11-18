import sqlite3
conn = sqlite3.connect('data/leadgen.db')
names = ['Danube Properties','Ellington Properties Development LLC','Arada','Reportage Properties LLC','Eagle Hills UAE','Wynn Al Marjan Island','ORO24 Developments','Imtiaz Developments','Nshama','Azizi Developments','Object 1','Taraf','ORA Developers','Prestige One Developments','Meraas','Danube Group','RAK Properties','Aldar Estates','Select Group UAE','Tiger Group']
for n in names:
    r = conn.execute("SELECT id, name, domain FROM companies WHERE name=? AND sector='real_estate'", (n,)).fetchone()
    if r:
        print(f"{r[0]:5} | {r[1][:32]:32} | {r[2] or 'NO DOMAIN'}")
    else:
        print(f"  ?   | {n[:32]:32} | not found by exact name")
conn.close()
