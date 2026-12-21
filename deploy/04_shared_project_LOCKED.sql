-- SHARED-PROJECT PHASE 1 (explicit approval required): create isolated, EMPTY, inaccessible schemas.
-- Do not add API schemas to PostgREST, add users, or import data.
-- Do not write to existing public/private/auth/realtime schemas.
BEGIN;
SET LOCAL lock_timeout='2s';
SET LOCAL statement_timeout='30s';
-- V0.8 REVIEW ONLY. Local SQL validation; shared-project locked staging only with explicit approval.
-- No foreign keys to auth.users: cross-schema reference triggers/locks otherwise modify shared auth metadata.
-- Do not run on the existing center production database.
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
-- Optional isolated-test stage. NEVER apply against the existing production project.
-- Requires inspected dedicated test project and verified migration 01.
-- This only reads approved monthly utility amounts and operations, not drafts, users, or account credentials.
CREATE SCHEMA ecoon_api;
REVOKE ALL ON SCHEMA ecoon_api FROM PUBLIC, anon, authenticated;
CREATE FUNCTION ecoon_api.approved_report(p_facility text,p_year int)
RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE result jsonb;
BEGIN
 IF auth.uid() IS NULL OR NOT EXISTS (
  SELECT 1 FROM ecoon.membership m WHERE m.facility_id=p_facility AND m.user_id=auth.uid() AND m.active
 ) THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF p_year IS NULL OR p_year NOT BETWEEN 2017 AND 2100 THEN RAISE EXCEPTION 'invalid year'; END IF;
 SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
     'year',q.year,'month',q.month,'revision',q.revision,
     'visits',o.visits,'actual_days',o.actual_days,
     'utility',coalesce((SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object('kind',u.kind,'amount',u.amount,'quantity',u.quantity,'quantity_unit',u.quantity_unit) ORDER BY u.kind) FROM ecoon.utility_item u WHERE u.revision_id=q.id),'[]'::jsonb)
   ) ORDER BY q.month),'[]'::jsonb)
 INTO result
 FROM ecoon.approved_latest q LEFT JOIN ecoon.operations_item o ON o.revision_id=q.id
 WHERE q.facility_id=p_facility AND q.year=p_year;
 RETURN result;
END;
$$;
REVOKE ALL ON FUNCTION ecoon_api.approved_report(text,int) FROM PUBLIC, anon, authenticated;
-- Do not add ecoon_api to exposed schemas until two-facility authorization tests pass.
-- V0.8: isolated PostgreSQL validation. Do not execute in a live shared project before approval.
CREATE FUNCTION ecoon.member_role(p_facility text) RETURNS text
LANGUAGE sql STABLE SECURITY INVOKER SET search_path='' AS $$
 SELECT role FROM ecoon.membership WHERE facility_id=p_facility AND user_id=auth.uid() AND active
$$;
CREATE FUNCTION ecoon.input_number(p_obj jsonb,p_key text,p_integer boolean) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE SECURITY INVOKER SET search_path='' AS $$
DECLARE v jsonb; n numeric;
BEGIN
 v=p_obj->p_key;
 IF v IS NULL OR v='null'::jsonb THEN RETURN NULL; END IF;
 IF pg_catalog.jsonb_typeof(v)<>'number' THEN RAISE EXCEPTION 'invalid number: %',p_key USING ERRCODE='22023'; END IF;
 n=(v#>>'{}')::numeric;
 IF n<0 OR n>10000000000000 OR (p_integer AND n<>pg_catalog.trunc(n)) THEN
  RAISE EXCEPTION 'number outside allowed range: %',p_key USING ERRCODE='22023';
 END IF;
 RETURN n;
END $$;
CREATE FUNCTION ecoon_api.save_monthly_draft(p_facility text,p_payload jsonb,p_expected_revision bigint DEFAULT NULL)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE y integer; m integer; oldrow record; rid bigint; rev integer; k text; item jsonb; a numeric; q numeric; t numeric;
 v numeric; youth numeric; scheduled numeric; actual numeric; maxdays integer; any_data boolean:=false;
 actor uuid:=auth.uid();
BEGIN
 IF actor IS NULL OR ecoon.member_role(p_facility) IS DISTINCT FROM 'editor' THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF pg_catalog.jsonb_typeof(p_payload) IS DISTINCT FROM 'object' THEN RAISE EXCEPTION 'invalid payload' USING ERRCODE='22023'; END IF;
 y=ecoon.input_number(p_payload,'year',true); m=ecoon.input_number(p_payload,'month',true);
 IF y IS NULL OR y NOT BETWEEN 2027 AND 2100 OR m IS NULL OR m NOT BETWEEN 1 AND 12 THEN RAISE EXCEPTION 'invalid period' USING ERRCODE='22023'; END IF;
 maxdays=extract(day from (pg_catalog.make_date(y,m,1)+interval '1 month - 1 day'))::integer;
 v=ecoon.input_number(p_payload,'visits',true); youth=ecoon.input_number(p_payload,'youth',true);
 scheduled=ecoon.input_number(p_payload,'scheduled_days',true); actual=ecoon.input_number(p_payload,'actual_days',true);
 IF youth>v OR scheduled>maxdays OR actual>maxdays THEN RAISE EXCEPTION 'invalid operations values' USING ERRCODE='22023'; END IF;
 any_data=v IS NOT NULL OR youth IS NOT NULL OR scheduled IS NOT NULL OR actual IS NOT NULL;
 -- The same lock is used by transition_monthly. Lock key scoped to facility + period.
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_facility||':'||y||':'||m,0));
 SELECT * INTO oldrow FROM ecoon.revision_status WHERE facility_id=p_facility AND year=y AND month=m ORDER BY revision DESC LIMIT 1;
 IF oldrow.id IS DISTINCT FROM p_expected_revision THEN RAISE EXCEPTION 'revision conflict' USING ERRCODE='40001'; END IF;
 IF oldrow.state='submitted' THEN RAISE EXCEPTION 'submitted revision is locked' USING ERRCODE='22023'; END IF;
 IF oldrow.state IN ('draft','rejected') AND oldrow.created_by IS DISTINCT FROM actor THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 rev=coalesce(oldrow.revision,0)+1;
 INSERT INTO ecoon.monthly_revision(facility_id,year,month,revision,parent_id,created_by)
 VALUES(p_facility,y,m,rev,oldrow.id,actor) RETURNING id INTO rid;
 FOREACH k IN ARRAY ARRAY['electric','gas','water'] LOOP
  item=p_payload->'utility'->k;
  IF pg_catalog.jsonb_typeof(item) IS DISTINCT FROM 'object' THEN RAISE EXCEPTION 'missing utility object: %',k USING ERRCODE='22023'; END IF;
  a=ecoon.input_number(item,'amount',true);q=ecoon.input_number(item,'quantity',false);t=ecoon.input_number(item,'tariff',false);
  IF a IS NULL AND q IS NOT NULL THEN RAISE EXCEPTION 'quantity requires bill amount' USING ERRCODE='22023'; END IF;
  any_data=any_data OR a IS NOT NULL;
  INSERT INTO ecoon.utility_item(revision_id,kind,amount,quantity,quantity_unit,effective_rate,official_tariff,billing_status)
  VALUES(rid,k,a,q,CASE k WHEN 'electric' THEN 'kWh' WHEN 'water' THEN 'm³' ELSE '원본 단위 미확정' END,
   CASE WHEN q>0 THEN a/q ELSE NULL END,t,CASE WHEN a IS NULL THEN 'not_recorded' ELSE 'recorded' END);
 END LOOP;
 IF NOT any_data THEN RAISE EXCEPTION 'empty monthly record' USING ERRCODE='22023'; END IF;
 INSERT INTO ecoon.operations_item(revision_id,visits,youth,scheduled_days,actual_days) VALUES(rid,v,youth,scheduled,actual);
 INSERT INTO ecoon.status_event(revision_id,state,actor) VALUES(rid,'draft',actor);
 RETURN rid;
END $$;
CREATE FUNCTION ecoon_api.transition_monthly(p_facility text,p_revision bigint,p_state text,p_reason text DEFAULT NULL)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE member text; actor uuid:=auth.uid(); r record; latest bigint;
BEGIN
 member=ecoon.member_role(p_facility);
 IF actor IS NULL OR member IS NULL OR member NOT IN ('editor','reviewer') THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM ecoon.revision_status WHERE facility_id=p_facility AND id=p_revision AND year>=2027;
 IF r.id IS NULL THEN RAISE EXCEPTION 'record unavailable' USING ERRCODE='42501'; END IF;
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_facility||':'||r.year||':'||r.month,0));
 SELECT * INTO r FROM ecoon.revision_status WHERE facility_id=p_facility AND id=p_revision;
 SELECT id INTO latest FROM ecoon.monthly_revision WHERE facility_id=p_facility AND year=r.year AND month=r.month ORDER BY revision DESC LIMIT 1;
 IF latest IS DISTINCT FROM p_revision THEN RAISE EXCEPTION 'revision conflict' USING ERRCODE='40001'; END IF;
 IF p_state='submitted' AND r.state='draft' AND member='editor' AND r.created_by=actor THEN NULL;
 ELSIF p_state IN ('approved','rejected') AND r.state='submitted' AND member='reviewer' AND r.created_by IS DISTINCT FROM actor THEN
  IF p_state='rejected' AND (p_reason IS NULL OR pg_catalog.length(pg_catalog.btrim(p_reason)) NOT BETWEEN 1 AND 1000) THEN
   RAISE EXCEPTION 'rejection reason required' USING ERRCODE='22023';
  END IF;
 ELSE RAISE EXCEPTION 'transition denied' USING ERRCODE='42501'; END IF;
 IF p_reason IS NOT NULL AND pg_catalog.length(p_reason)>1000 THEN RAISE EXCEPTION 'reason too long' USING ERRCODE='22023'; END IF;
 INSERT INTO ecoon.status_event(revision_id,state,actor,reason) VALUES(r.id,p_state,actor,p_reason);
 RETURN r.id;
END $$;
CREATE FUNCTION ecoon_api.review_queue(p_facility text,p_year int)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path='' AS $$
DECLARE member text:=ecoon.member_role(p_facility); result jsonb;
BEGIN
 IF auth.uid() IS NULL OR member IS NULL THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF p_year IS NULL OR p_year NOT BETWEEN 2017 AND 2100 THEN RAISE EXCEPTION 'invalid period' USING ERRCODE='22023'; END IF;
 SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object('id',r.id,'year',r.year,'month',r.month,'revision',r.revision,'state',r.state,'created_by',r.created_by) ORDER BY r.month,r.revision),'[]'::jsonb)
 INTO result FROM ecoon.revision_status r WHERE r.facility_id=p_facility AND r.year=p_year
 AND (r.state='approved' OR (member='editor' AND r.created_by=auth.uid()) OR (member='reviewer' AND r.state<>'draft'));
 RETURN result;
END $$;
REVOKE ALL ON FUNCTION ecoon.member_role(text),ecoon.input_number(jsonb,text,boolean) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION ecoon_api.save_monthly_draft(text,jsonb,bigint),ecoon_api.transition_monthly(text,bigint,text,text),ecoon_api.review_queue(text,int) FROM PUBLIC,anon,authenticated;
-- API schema still NOT added to exposed schemas. Actual Supabase JWT and multi-session tests remain mandatory.
REVOKE ALL ON SCHEMA ecoon,ecoon_api FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA ecoon FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA ecoon FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ecoon,ecoon_api FROM PUBLIC,anon,authenticated;
COMMIT;
