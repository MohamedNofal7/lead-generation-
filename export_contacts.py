import pandas as pd
import sqlite3

conn = sqlite3.connect('data/leadgen.db')

df = pd.read_sql_query('''
    SELECT
        comp.name as company,
        comp.city,
        comp.sector,
        comp.website,
        cont.full_name as contact_name,
        cont.title,
        cont.email,
        cont.linkedin_url,
        cont.personalisation_line,
        cont.pain_point,
        cont.reference_client
    FROM contacts cont
    JOIN companies comp ON comp.id = cont.company_id
    ORDER BY comp.name, cont.title
''', conn)

conn.close()

df.insert(0, 'No', range(1, len(df)+1))
df = df.fillna('')
df.to_excel('UAE_Contacts.xlsx', index=False)
print(f'Exported {len(df)} contacts to UAE_Contacts.xlsx')
