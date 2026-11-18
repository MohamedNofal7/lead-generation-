import sqlite3
from datetime import date
conn = sqlite3.connect('data/leadgen.db'); cur = conn.cursor()
today = date.today().isoformat()
for email,angle in [("arz@eaglehills.com","CFO/multi-country"),("dr.softproz@eaglehills.com","IT/hospitality"),("av@eaglehills.com","IT/security-ops")]:
    hit = cur.execute("SELECT id,company_id FROM contacts WHERE email=?", (email,)).fetchone()
    cur.execute("INSERT OR IGNORE INTO outreach_log (contact_id,company_id,channel,angle,status,contacted_on,last_touch_on,touches,followup_due) VALUES (?,?,?,?,?,?,?,?,date(?,'+5 days'))",(hit[0],hit[1],"email",angle,"contacted",today,today,1,today))
    print("Logged", email)
conn.commit(); conn.close()
