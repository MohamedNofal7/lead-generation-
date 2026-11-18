Open LINKEDIN_BUILD_SPEC.md and replace its entire contents with the 
following markdown, exactly as written between the triple-dashes below. 
Do not interpret it as instructions yet — just write it to the file.

---
# LinkedIn Outreach Module — Build Spec

## Stage 1 scope: manual sending, AI-drafted messages, no browser automation.

## Operator context
- Lubab Musthafa, Sales Account Manager, sole operator
- Sends manually from free LinkedIn account
- Volume cap: 15 connection requests/day (75/week)
- Opener style: "Dear Mr. [LastName]," — formal, MENA B2B norm
- No sign-off (LinkedIn shows sender identity)
- Target first DM length: 80 words, hard cap 100

## Chunk 1 tasks

### Task 1.1 — Update requirements.txt
Add: openpyxl>=3.1.0

### Task 1.2 — Create migration file
Path: migrations/003_linkedin_outreach.sql
Create migrations/ folder if it does not exist.

SQL contents:

CREATE TABLE IF NOT EXISTS linkedin_outreach (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL,
    company_id INTEGER NOT NULL,
    linkedin_url TEXT,
    angle TEXT,
    connection_note TEXT,
    first_dm TEXT,
    followup_1 TEXT,
    followup_2 TEXT,
    status TEXT DEFAULT 'queued',
    request_sent_at DATETIME,
    accepted_at DATETIME,
    first_dm_sent_at DATETIME,
    followup_1_sent_at DATETIME,
    followup_2_sent_at DATETIME,
    replied_at DATETIME,
    reply_classification TEXT,
    reply_excerpt TEXT,
    next_action TEXT,
    next_action_due DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (contact_id) REFERENCES contacts(id),
    FOREIGN KEY (company_id) REFERENCES companies(id),
    UNIQUE(contact_id)
);

CREATE INDEX IF NOT EXISTS idx_linkedin_status ON linkedin_outreach(status);
CREATE INDEX IF NOT EXISTS idx_linkedin_next_action ON linkedin_outreach(next_action_due);

### Constraints
- Do NOT create agents/linkedin_agent.py yet
- Do NOT modify main.py yet
- Do NOT run the migration yet
- Do NOT install openpyxl yet
- Stop after writing requirements.txt and the migration file
---

After writing the file, confirm by showing me its first 10 lines.