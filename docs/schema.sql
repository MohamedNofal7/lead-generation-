CREATE TABLE companies (
	id INTEGER NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	domain VARCHAR(255), 
	website VARCHAR(512), 
	industry VARCHAR(100), 
	sector VARCHAR(100), 
	employee_count INTEGER, 
	employee_range VARCHAR(50), 
	revenue VARCHAR(50), 
	headquarters VARCHAR(255), 
	country VARCHAR(100), 
	city VARCHAR(100), 
	description TEXT, 
	technologies JSON, 
	funding_stage VARCHAR(50), 
	total_funding VARCHAR(50), 
	founded_year INTEGER, 
	linkedin_url VARCHAR(512), 
	apollo_id VARCHAR(100), 
	icp_score FLOAT, 
	signal_count INTEGER, 
	raw_data JSON, 
	created_at DATETIME, 
	updated_at DATETIME, tech_stack TEXT, tech_finance TEXT, tech_hr TEXT, tech_sales TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (apollo_id)
);
CREATE UNIQUE INDEX ix_companies_domain ON companies (domain);
CREATE INDEX ix_companies_name ON companies (name);
CREATE TABLE scrape_runs (
	id INTEGER NOT NULL, 
	run_id VARCHAR(100), 
	source VARCHAR(100), 
	sector VARCHAR(100), 
	status VARCHAR(50), 
	leads_found INTEGER, 
	leads_enriched INTEGER, 
	leads_qualified INTEGER, 
	errors INTEGER, 
	started_at DATETIME, 
	completed_at DATETIME, 
	error_log JSON, 
	run_metadata JSON, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_scrape_runs_run_id ON scrape_runs (run_id);
CREATE TABLE contacts (
	id INTEGER NOT NULL, 
	company_id INTEGER NOT NULL, 
	first_name VARCHAR(100), 
	last_name VARCHAR(100), 
	full_name VARCHAR(200), 
	title VARCHAR(200), 
	email VARCHAR(255), 
	email_verified BOOLEAN, 
	phone VARCHAR(50), 
	linkedin_url VARCHAR(512), 
	apollo_id VARCHAR(100), 
	lusha_id VARCHAR(100), 
	seniority VARCHAR(50), 
	department VARCHAR(100), 
	is_decision_maker BOOLEAN, 
	raw_data JSON, 
	created_at DATETIME, 
	updated_at DATETIME, personalisation_line TEXT, pain_point TEXT, reference_client TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id), 
	UNIQUE (apollo_id)
);
CREATE INDEX ix_contacts_full_name ON contacts (full_name);
CREATE INDEX ix_contacts_email ON contacts (email);
CREATE TABLE signals (
	id INTEGER NOT NULL, 
	company_id INTEGER NOT NULL, 
	signal_type VARCHAR(17) NOT NULL, 
	title VARCHAR(255), 
	description TEXT, 
	source_url VARCHAR(512), 
	source_name VARCHAR(100), 
	detected_at DATETIME, 
	relevance_score FLOAT, 
	raw_data JSON, playbook_key VARCHAR(100), signal_category VARCHAR(50), detected_value VARCHAR(512), expires_at DATETIME, decayed_score FLOAT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);
CREATE TABLE leads (
	id INTEGER NOT NULL, 
	company_id INTEGER NOT NULL, 
	contact_id INTEGER, 
	status VARCHAR(12), 
	score FLOAT, 
	source VARCHAR(100), 
	source_url VARCHAR(512), 
	sector VARCHAR(100), 
	notes TEXT, 
	ai_summary TEXT, 
	qualification_reason TEXT, 
	assigned_to VARCHAR(100), 
	scrape_run_id VARCHAR(100), 
	created_at DATETIME, 
	updated_at DATETIME, urgency_tier VARCHAR(20), primary_playbook_key VARCHAR(100), signal_stack_score FLOAT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id), 
	FOREIGN KEY(contact_id) REFERENCES contacts (id)
);
CREATE TABLE apollo_credit_log (
	id INTEGER NOT NULL, 
	operation VARCHAR(50) NOT NULL, 
	credits_used INTEGER NOT NULL, 
	context VARCHAR(255), 
	recorded_at DATETIME, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_apollo_credit_log_recorded_at ON apollo_credit_log (recorded_at);
CREATE TABLE prospect_signals (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id    INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    signal_type   TEXT NOT NULL CHECK(signal_type IN (
                      'hiring_erp_role',
                      'expansion_news',
                      'funding_round',
                      'leadership_change',
                      'tech_stack_mention',
                      'regulatory_change'
                  )),
    signal_source TEXT,
    signal_date   DATE,
    signal_strength INTEGER CHECK(signal_strength BETWEEN 1 AND 5),
    signal_excerpt  TEXT,
    created_at    DATETIME DEFAULT (datetime('now'))
);
CREATE INDEX ix_prospect_signals_company_id ON prospect_signals(company_id);
CREATE INDEX ix_prospect_signals_signal_type ON prospect_signals(signal_type);
CREATE INDEX ix_prospect_signals_signal_date ON prospect_signals(signal_date);
CREATE TABLE linkedin_outreach (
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
CREATE INDEX idx_linkedin_status ON linkedin_outreach(status);
CREATE INDEX idx_linkedin_next_action ON linkedin_outreach(next_action_due);
CREATE TABLE users (
	id INTEGER NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	last_login DATETIME, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE TABLE outreach_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER, company_id INTEGER,
    channel TEXT, angle TEXT,
    status TEXT DEFAULT 'contacted',
    contacted_on DATE, last_touch_on DATE, touches INTEGER DEFAULT 1,
    replied INTEGER DEFAULT 0, replied_on DATE, reply_notes TEXT,
    followup_due DATE, next_action TEXT, notes TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME,
    UNIQUE(contact_id, channel));
