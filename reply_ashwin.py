import sqlite3
from datetime import date
conn = sqlite3.connect('data/leadgen.db'); cur = conn.cursor()
today = date.today().isoformat()
hit = cur.execute("SELECT id FROM contacts WHERE email='av@eaglehills.com'").fetchone()
cur.execute("UPDATE outreach_log SET status='replied', replied=1, replied_on=?, reply_notes=?, followup_due=date(?, '+90 days'), next_action=?, last_touch_on=? WHERE contact_id=?",(today,"Soft no - no current requirement, said will keep posted","Nurture check-in in ~3 months",today,today,hit[0]))
conn.commit()
print("Updated Ashwin: replied, nurture date set", cur.execute("SELECT followup_due FROM outreach_log WHERE contact_id=?",(hit[0],)).fetchone()[0])
conn.close()
