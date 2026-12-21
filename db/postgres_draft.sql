-- V0.8 REVIEW ONLY. Local SQL validation; shared-project locked staging only with explicit approval.
-- No foreign keys to auth.users: cross-schema reference triggers/locks otherwise modify shared auth metadata.
-- Do not run on the existing center production database.
BEGIN;
CREATE SCHEMA ecoon;
REVOKE ALL ON SCHEMA ecoon FROM PUBLIC, anon, authenticated;
CREATE TABLE ecoon.facility (
 id text PRIMARY KEY, name text NOT NULL
);
CREATE TABLE ecoon.membership (
 facility_id text REFERENCES ecoon.facility(id), user_id uuid,
 role text NOT NULL CHECK(role IN('viewer','editor','reviewer','admin')), active boolean NOT NULL DEFAULT true,
 PRIMARY KEY(facility_id,user_id)
);
CREATE TABLE ecoon.source_batch (
 id text PRIMARY KEY, description text NOT NULL, sha256 text NOT NULL UNIQUE,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE ecoon.monthly_revision (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 facility_id text NOT NULL REFERENCES ecoon.facility(id),
 year int NOT NULL CHECK(year BETWEEN 2017 AND 2100), month int NOT NULL CHECK(month BETWEEN 1 AND 12),
 revision int NOT NULL CHECK(revision>0), parent_id bigint REFERENCES ecoon.monthly_revision(id),
 batch_id text REFERENCES ecoon.source_batch(id), created_by uuid,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(facility_id,year,month,revision), CHECK(created_by IS NOT NULL OR batch_id IS NOT NULL)
);
CREATE TABLE ecoon.utility_item (
 revision_id bigint REFERENCES ecoon.monthly_revision(id), kind text CHECK(kind IN('electric','gas','water')),
 amount bigint CHECK(amount>=0), quantity numeric CHECK(quantity>=0), quantity_unit text NOT NULL,
 effective_rate numeric CHECK(effective_rate>=0), official_tariff numeric CHECK(official_tariff>=0),
 billing_status text NOT NULL CHECK(billing_status IN('recorded','not_recorded')),
 CHECK((billing_status='recorded' AND amount IS NOT NULL) OR
 (billing_status='not_recorded' AND amount IS NULL AND quantity IS NULL AND effective_rate IS NULL)),
 PRIMARY KEY(revision_id,kind)
);
CREATE TABLE ecoon.operations_item (
 revision_id bigint PRIMARY KEY REFERENCES ecoon.monthly_revision(id),
 visits bigint CHECK(visits>=0), youth bigint CHECK(youth>=0 AND (visits IS NULL OR youth<=visits)),
 scheduled_days int CHECK(scheduled_days BETWEEN 0 AND 31),
 actual_days int CHECK(actual_days BETWEEN 0 AND 31),
 covid_open_days int CHECK(covid_open_days BETWEEN 0 AND 31)
);
CREATE TABLE ecoon.status_event (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, revision_id bigint NOT NULL REFERENCES ecoon.monthly_revision(id),
 state text NOT NULL CHECK(state IN('draft','submitted','approved','rejected')),
 actor uuid, reason text, created_at timestamptz NOT NULL DEFAULT now(),
 CHECK(state<>'rejected' OR nullif(trim(reason),'') IS NOT NULL)
);
CREATE INDEX ON ecoon.status_event(revision_id,id DESC);
CREATE TABLE ecoon.equipment (
 facility_id text REFERENCES ecoon.facility(id), id text, model text NOT NULL, floor text, spaces text,
 connections text, runtime_hours numeric CHECK(runtime_hours>=0), oil_hours numeric CHECK(oil_hours>=0),
 batch_id text REFERENCES ecoon.source_batch(id), PRIMARY KEY(facility_id,id)
);
CREATE TABLE ecoon.repair (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, facility_id text NOT NULL, equipment_id text NOT NULL,
 date_raw text NOT NULL, description text NOT NULL, batch_id text REFERENCES ecoon.source_batch(id),
 FOREIGN KEY(facility_id,equipment_id) REFERENCES ecoon.equipment(facility_id,id),
 UNIQUE(facility_id,equipment_id,date_raw,description)
);
CREATE TABLE ecoon.weather_daily (
 station text, observed_date date, mean_temp numeric, max_temp numeric, min_temp numeric,
 solar_hours numeric CHECK(solar_hours BETWEEN 0 AND 24), source text NOT NULL, quality text NOT NULL,
 PRIMARY KEY(station,observed_date)
);
CREATE TABLE ecoon.solar_daily (
 facility_id text REFERENCES ecoon.facility(id), observed_date date, generation_kwh numeric CHECK(generation_kwh>=0),
 self_consumed_kwh numeric CHECK(self_consumed_kwh>=0 AND (generation_kwh IS NULL OR self_consumed_kwh<=generation_kwh)),
 source text NOT NULL, PRIMARY KEY(facility_id,observed_date)
);
CREATE TABLE ecoon.forecast_run (
 id text PRIMARY KEY, facility_id text NOT NULL REFERENCES ecoon.facility(id), basis text NOT NULL,
 as_of date, model_json jsonb NOT NULL, provisional boolean NOT NULL DEFAULT true
);
CREATE TABLE ecoon.forecast_month (
 run_id text REFERENCES ecoon.forecast_run(id), year int NOT NULL, month int CHECK(month BETWEEN 1 AND 12),
 electric bigint CHECK(electric>=0), gas bigint CHECK(gas>=0), water bigint CHECK(water>=0),
 PRIMARY KEY(run_id,year,month)
);
CREATE TABLE ecoon.review_event (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, facility_id text NOT NULL REFERENCES ecoon.facility(id),
 alert_key text NOT NULL, state text NOT NULL CHECK(state IN('checking','resolved','reopened')),
 actor uuid NOT NULL, note text NOT NULL CHECK(length(trim(note)) BETWEEN 1 AND 1000),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE ecoon.goal_revision (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, facility_id text NOT NULL REFERENCES ecoon.facility(id),
 year int NOT NULL CHECK(year BETWEEN 2027 AND 2100), kind text NOT NULL CHECK(kind IN('electric','gas','water')),
 metric text NOT NULL CHECK(metric IN('quantity','amount')), baseline_year int NOT NULL CHECK(baseline_year BETWEEN 2017 AND year-1),
 reduction_pct numeric NOT NULL CHECK(reduction_pct>0 AND reduction_pct<=50), baseline_snapshot jsonb NOT NULL,
 actor uuid NOT NULL, note text NOT NULL CHECK(length(trim(note)) BETWEEN 1 AND 1000),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE VIEW ecoon.revision_status WITH (security_invoker=true) AS
SELECT r.*,(SELECT e.state FROM ecoon.status_event e WHERE e.revision_id=r.id ORDER BY e.id DESC LIMIT 1) AS state
FROM ecoon.monthly_revision r;
CREATE VIEW ecoon.approved_latest WITH (security_invoker=true) AS
SELECT DISTINCT ON (facility_id,year,month) * FROM ecoon.revision_status
WHERE state='approved' ORDER BY facility_id,year,month,revision DESC;
CREATE FUNCTION ecoon.prevent_change() RETURNS trigger LANGUAGE plpgsql SET search_path='' AS $$
BEGIN RAISE EXCEPTION 'append-only history'; END;
$$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['monthly_revision','utility_item','operations_item','status_event','review_event','goal_revision'] LOOP
  EXECUTE format('CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON ecoon.%I FOR EACH ROW EXECUTE FUNCTION ecoon.prevent_change()',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['facility','membership','source_batch','monthly_revision','utility_item','operations_item','status_event','equipment','repair','weather_daily','solar_daily','forecast_run','forecast_month','review_event','goal_revision'] LOOP
  EXECUTE format('ALTER TABLE ecoon.%I ENABLE ROW LEVEL SECURITY',t);
 END LOOP;
END $$;
-- Deliberate fail-closed posture. No client policies/grants before verified RPC and authorization tests.
REVOKE ALL ON ALL TABLES IN SCHEMA ecoon FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA ecoon FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ecoon FROM PUBLIC, anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA ecoon REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA ecoon REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC, anon, authenticated;
COMMIT;
