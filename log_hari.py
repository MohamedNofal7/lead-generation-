import sqlite3
from datetime import date
conn = sqlite3.connect('data/leadgen.db'); cur = conn.cursor()
today = date.today().isoformat()
hit = cur.execute("SELECT id,company_id FROM contacts WHERE email='hari@nshama.ae'").fetchone()
cur.execute("INSERT OR IGNORE INTO outreach_log (contact_id,company_id,channel,angle,status,contacted_on,last_touch_on,touches,followup_due) VALUES (?,?,?,?,?,?,?,?,date(?,'+5 days'))",(hit[0],hit[1],"email","IT/property","contacted",today,today,1,today))
conn.commit()
print("Logged hari@nshama.ae, follow-up", cur.execute("SELECT followup_due FROM outreach_log WHERE contact_id=?",(hit[0],)).fetchone()[0])
conn.close()
