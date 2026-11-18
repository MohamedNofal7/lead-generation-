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