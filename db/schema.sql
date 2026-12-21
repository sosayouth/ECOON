PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS facility(id TEXT PRIMARY KEY,name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_batch(id TEXT PRIMARY KEY,description TEXT NOT NULL,sha256 TEXT NOT NULL UNIQUE,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS monthly_revision(
 id INTEGER PRIMARY KEY,facility_id TEXT NOT NULL REFERENCES facility(id),year INTEGER NOT NULL CHECK(year BETWEEN 2017 AND 2100),month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
 revision INTEGER NOT NULL CHECK(revision>0),parent_id INTEGER REFERENCES monthly_revision(id),batch_id TEXT REFERENCES source_batch(id),created_by TEXT NOT NULL,created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(facility_id,year,month,revision));
CREATE TABLE IF NOT EXISTS utility_item(revision_id INTEGER NOT NULL REFERENCES monthly_revision(id),kind TEXT NOT NULL CHECK(kind IN('electric','gas','water')),amount INTEGER CHECK(amount>=0),quantity REAL CHECK(quantity>=0),quantity_unit TEXT NOT NULL,
 effective_rate REAL CHECK(effective_rate>=0),official_tariff REAL CHECK(official_tariff>=0),billing_status TEXT NOT NULL CHECK(billing_status IN('recorded','not_recorded')),
 CHECK((billing_status='recorded' AND amount IS NOT NULL) OR (billing_status='not_recorded' AND amount IS NULL AND quantity IS NULL AND effective_rate IS NULL)),PRIMARY KEY(revision_id,kind));
CREATE TABLE IF NOT EXISTS operations_item(revision_id INTEGER PRIMARY KEY REFERENCES monthly_revision(id),visits INTEGER CHECK(visits>=0),youth INTEGER CHECK(youth>=0 AND (visits IS NULL OR youth<=visits)),scheduled_days INTEGER CHECK(scheduled_days BETWEEN 0 AND 31),actual_days INTEGER CHECK(actual_days BETWEEN 0 AND 31),covid_open_days INTEGER CHECK(covid_open_days BETWEEN 0 AND 31));
CREATE TABLE IF NOT EXISTS status_event(id INTEGER PRIMARY KEY,revision_id INTEGER NOT NULL REFERENCES monthly_revision(id),state TEXT NOT NULL CHECK(state IN('draft','submitted','approved','rejected')),actor TEXT NOT NULL,reason TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_events_revision ON status_event(revision_id,id DESC);
CREATE TABLE IF NOT EXISTS equipment(id TEXT PRIMARY KEY,facility_id TEXT NOT NULL REFERENCES facility(id),model TEXT NOT NULL,floor TEXT,spaces TEXT,connections TEXT,runtime_hours REAL,oil_hours REAL,batch_id TEXT REFERENCES source_batch(id));
CREATE TABLE IF NOT EXISTS repair(id INTEGER PRIMARY KEY,equipment_id TEXT NOT NULL REFERENCES equipment(id),date_raw TEXT NOT NULL,description TEXT NOT NULL,batch_id TEXT REFERENCES source_batch(id),UNIQUE(equipment_id,date_raw,description));
CREATE TABLE IF NOT EXISTS weather_daily(station TEXT NOT NULL,observed_date TEXT NOT NULL,mean_temp REAL,max_temp REAL,min_temp REAL,solar_hours REAL,source TEXT NOT NULL,quality TEXT NOT NULL,PRIMARY KEY(station,observed_date));
CREATE TABLE IF NOT EXISTS solar_daily(facility_id TEXT NOT NULL REFERENCES facility(id),observed_date TEXT NOT NULL,generation_kwh REAL CHECK(generation_kwh>=0),self_consumed_kwh REAL CHECK(self_consumed_kwh>=0 AND (generation_kwh IS NULL OR self_consumed_kwh<=generation_kwh)),source TEXT NOT NULL,PRIMARY KEY(facility_id,observed_date));
CREATE TABLE IF NOT EXISTS forecast_run(id TEXT PRIMARY KEY,facility_id TEXT NOT NULL REFERENCES facility(id),basis TEXT NOT NULL,as_of TEXT NOT NULL,model_json TEXT NOT NULL,provisional INTEGER NOT NULL CHECK(provisional IN(0,1)));
CREATE TABLE IF NOT EXISTS forecast_month(run_id TEXT NOT NULL REFERENCES forecast_run(id),year INTEGER NOT NULL,month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),electric INTEGER,gas INTEGER,water INTEGER,PRIMARY KEY(run_id,year,month));
CREATE VIEW IF NOT EXISTS revision_status AS SELECT r.*,(SELECT state FROM status_event e WHERE e.revision_id=r.id ORDER BY e.id DESC LIMIT 1) AS state FROM monthly_revision r;
CREATE VIEW IF NOT EXISTS approved_latest AS SELECT r.* FROM revision_status r WHERE r.state='approved' AND NOT EXISTS(SELECT 1 FROM revision_status newer WHERE newer.facility_id=r.facility_id AND newer.year=r.year AND newer.month=r.month AND newer.state='approved' AND newer.revision>r.revision);
-- History is append-only: updates/deletes blocked, including administrative edits through this local API.
CREATE TRIGGER IF NOT EXISTS revision_no_update BEFORE UPDATE ON monthly_revision BEGIN SELECT RAISE(ABORT,'append-only revision');END;
CREATE TRIGGER IF NOT EXISTS revision_no_delete BEFORE DELETE ON monthly_revision BEGIN SELECT RAISE(ABORT,'append-only revision');END;
CREATE TRIGGER IF NOT EXISTS line_no_update BEFORE UPDATE ON utility_item BEGIN SELECT RAISE(ABORT,'append-only utility');END;
CREATE TRIGGER IF NOT EXISTS line_no_delete BEFORE DELETE ON utility_item BEGIN SELECT RAISE(ABORT,'append-only utility');END;
CREATE TRIGGER IF NOT EXISTS ops_no_update BEFORE UPDATE ON operations_item BEGIN SELECT RAISE(ABORT,'append-only operation');END;
CREATE TRIGGER IF NOT EXISTS ops_no_delete BEFORE DELETE ON operations_item BEGIN SELECT RAISE(ABORT,'append-only operation');END;
CREATE TRIGGER IF NOT EXISTS status_no_update BEFORE UPDATE ON status_event BEGIN SELECT RAISE(ABORT,'append-only event');END;
CREATE TRIGGER IF NOT EXISTS status_no_delete BEFORE DELETE ON status_event BEGIN SELECT RAISE(ABORT,'append-only event');END;
-- V0.6: independent review notes and goal revisions. No hardware commands.
CREATE TABLE IF NOT EXISTS review_event(
 id INTEGER PRIMARY KEY, alert_key TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN('checking','resolved','reopened')),
 actor TEXT NOT NULL, note TEXT NOT NULL CHECK(length(trim(note))>0), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_review_event_key ON review_event(alert_key,id DESC);
CREATE TABLE IF NOT EXISTS goal_revision(
 id INTEGER PRIMARY KEY, facility_id TEXT NOT NULL REFERENCES facility(id), year INTEGER NOT NULL CHECK(year BETWEEN 2027 AND 2100),
 kind TEXT NOT NULL CHECK(kind IN('electric','gas','water')), metric TEXT NOT NULL CHECK(metric IN('quantity','amount')),
 baseline_year INTEGER NOT NULL CHECK(baseline_year>=2017 AND baseline_year<year), reduction_pct REAL NOT NULL CHECK(reduction_pct>0 AND reduction_pct<=50),
 baseline_snapshot TEXT NOT NULL, actor TEXT NOT NULL, note TEXT NOT NULL CHECK(length(trim(note))>0), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_goal_key ON goal_revision(facility_id,year,kind,metric,id DESC);
CREATE TRIGGER IF NOT EXISTS review_no_update BEFORE UPDATE ON review_event BEGIN SELECT RAISE(ABORT,'append-only review');END;
CREATE TRIGGER IF NOT EXISTS review_no_delete BEFORE DELETE ON review_event BEGIN SELECT RAISE(ABORT,'append-only review');END;
CREATE TRIGGER IF NOT EXISTS goal_no_update BEFORE UPDATE ON goal_revision BEGIN SELECT RAISE(ABORT,'append-only goal');END;
CREATE TRIGGER IF NOT EXISTS goal_no_delete BEFORE DELETE ON goal_revision BEGIN SELECT RAISE(ABORT,'append-only goal');END;
-- V0.7 local identity; no default accounts or passwords.
CREATE TABLE IF NOT EXISTS local_account(
 username TEXT PRIMARY KEY, display_name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN('editor','reviewer','viewer','admin')),
 salt TEXT NOT NULL, password_hash TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN(0,1)),
 generation INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS account_event(
 id INTEGER PRIMARY KEY, username TEXT NOT NULL REFERENCES local_account(username), action TEXT NOT NULL,
 actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TRIGGER IF NOT EXISTS account_event_no_update BEFORE UPDATE ON account_event BEGIN SELECT RAISE(ABORT,'append-only account event');END;
CREATE TRIGGER IF NOT EXISTS account_event_no_delete BEFORE DELETE ON account_event BEGIN SELECT RAISE(ABORT,'append-only account event');END;
