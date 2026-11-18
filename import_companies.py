import pandas as pd
import sqlite3

conn = sqlite3.connect('data/leadgen.db')
df = pd.read_sql_query('SELECT name, sector, industry, city, country, website, domain, employee_range, revenue, tech_stack, tech_finance, tech_hr, tech_sales FROM companies ORDER BY sector, name', conn)
conn.close()
df.insert(0, 'No', range(1, len(df)+1))
df.to_excel('UAE_Companies_Latest.xlsx', index=False)
print(f'Exported {len(df)} companies to UAE_Companies_Latest.xlsx')
