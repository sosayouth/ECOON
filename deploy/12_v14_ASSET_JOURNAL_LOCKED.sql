-- Candidate only; no live execution. Existing imported equipment, repairs and solar tables are untouched.
BEGIN;
SET LOCAL lock_timeout='2s';
SET LOCAL statement_timeout='30s';
CREATE TABLE ecoon.asset_journal_revision(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 facility_id text NOT NULL REFERENCES ecoon.facility(id),
 kind text NOT NULL CHECK(kind IN ('solar','runtime','repair','efficiency')),
 asset_id text,
 observed_date date NOT NULL CHECK(observed_date BETWEEN DATE '2017-01-01' AND DATE '2100-12-31'),
 reference text NOT NULL,
 revision int NOT NULL CHECK(revision>0),
 parent_id bigint REFERENCES ecoon.asset_journal_revision(id),
 author uuid NOT NULL,
 payload jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(facility_id,asset_id) REFERENCES ecoon.equipment(facility_id,id),
 CHECK((kind='solar' AND asset_id IS NULL) OR (kind<>'solar' AND asset_id IS NOT NULL))
);
CREATE UNIQUE INDEX asset_journal_revision_key ON ecoon.asset_journal_revision(facility_id,kind,coalesce(asset_id,''),observed_date,reference,revision);
CREATE TABLE ecoon.asset_journal_event(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 revision_id bigint NOT NULL REFERENCES ecoon.asset_journal_revision(id),
 state text NOT NULL CHECK(state IN ('draft','submitted','approved','rejected')),
 actor uuid NOT NULL, reason text,
 created_at timestamptz NOT NULL DEFAULT now(),
 CHECK(state<>'rejected' OR nullif(btrim(reason),'') IS NOT NULL)
);
CREATE INDEX ON ecoon.asset_journal_event(revision_id,id DESC);
ALTER TABLE ecoon.asset_journal_revision ENABLE ROW LEVEL SECURITY;
ALTER TABLE ecoon.asset_journal_event ENABLE ROW LEVEL SECURITY;
CREATE TRIGGER immutable_revision BEFORE UPDATE OR DELETE ON ecoon.asset_journal_revision FOR EACH ROW EXECUTE FUNCTION ecoon.prevent_change();
CREATE TRIGGER immutable_event BEFORE UPDATE OR DELETE ON ecoon.asset_journal_event FOR EACH ROW EXECUTE FUNCTION ecoon.prevent_change();
CREATE VIEW ecoon.asset_journal_status WITH(security_invoker=true) AS
 SELECT r.*,(SELECT e.state FROM ecoon.asset_journal_event e WHERE e.revision_id=r.id ORDER BY e.id DESC LIMIT 1) AS state
 FROM ecoon.asset_journal_revision r;
CREATE FUNCTION ecoon.asset_payload_v14(p_kind text,p jsonb) RETURNS jsonb LANGUAGE plpgsql IMMUTABLE SET search_path='' AS $$
DECLARE a numeric; b numeric; c numeric; src text; allowed text[];
BEGIN
 IF pg_catalog.jsonb_typeof(p) IS DISTINCT FROM 'object' OR pg_catalog.jsonb_typeof(p->'source') IS DISTINCT FROM 'string' THEN RAISE EXCEPTION 'source required' USING ERRCODE='22023'; END IF;
 src=pg_catalog.btrim(p->>'source');
 IF pg_catalog.length(src) NOT BETWEEN 1 AND 300 THEN RAISE EXCEPTION 'source length' USING ERRCODE='22023'; END IF;
 IF p_kind='solar' THEN
  allowed=ARRAY['source','generation','self_consumed','avoided_rate'];
  a=ecoon.input_number(p,'generation',false);b=ecoon.input_number(p,'self_consumed',false);c=ecoon.input_number(p,'avoided_rate',false);
  IF a IS NULL OR b>a OR (c IS NOT NULL AND b IS NULL) THEN RAISE EXCEPTION 'invalid solar' USING ERRCODE='22023'; END IF;
 ELSIF p_kind='runtime' THEN
  allowed=ARRAY['source','counter_hours','reset'];
  a=ecoon.input_number(p,'counter_hours',false);
  IF a IS NULL OR pg_catalog.jsonb_typeof(p->'reset') IS DISTINCT FROM 'boolean' THEN RAISE EXCEPTION 'invalid counter reading' USING ERRCODE='22023'; END IF;
 ELSIF p_kind='repair' THEN
  allowed=ARRAY['source','cost','description'];
  a=ecoon.input_number(p,'cost',true);
  IF pg_catalog.jsonb_typeof(p->'description') IS DISTINCT FROM 'string' OR pg_catalog.length(pg_catalog.btrim(p->>'description')) NOT BETWEEN 1 AND 1000 THEN RAISE EXCEPTION 'description required' USING ERRCODE='22023'; END IF;
 ELSIF p_kind='efficiency' THEN
  allowed=ARRAY['source','metric','rating','basis'];
  a=ecoon.input_number(p,'rating',false);
  IF a IS NULL OR a<=0 OR p->>'metric' IS NULL OR p->>'metric' NOT IN ('COP','APF','EER_W_W','GUE') OR p->>'basis' IS NULL OR p->>'basis' NOT IN ('rated','measured') THEN RAISE EXCEPTION 'invalid efficiency' USING ERRCODE='22023'; END IF;
 ELSE RAISE EXCEPTION 'invalid kind' USING ERRCODE='22023'; END IF;
 IF EXISTS(SELECT 1 FROM pg_catalog.jsonb_object_keys(p) AS k WHERE NOT k=ANY(allowed)) THEN RAISE EXCEPTION 'unknown field' USING ERRCODE='22023'; END IF;
 RETURN p;
END $$;
CREATE FUNCTION ecoon_api.save_asset_journal_v14(p_facility text,p_kind text,p_asset text,p_date date,p_reference text,p_payload jsonb,p_expected bigint DEFAULT NULL)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=auth.uid(); prev record; rid bigint; ref text; clean jsonb;
BEGIN
 IF actor IS NULL OR ecoon.member_role(p_facility) IS DISTINCT FROM 'editor' THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('ecoon-admin:'||p_facility,0));
 IF ecoon.member_role(p_facility) IS DISTINCT FROM 'editor' THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF p_date IS NULL OR p_date NOT BETWEEN DATE '2017-01-01' AND DATE '2100-12-31' THEN RAISE EXCEPTION 'invalid date' USING ERRCODE='22023'; END IF;
 clean=ecoon.asset_payload_v14(p_kind,p_payload);
 IF p_kind='solar' THEN
  IF p_asset IS NOT NULL THEN RAISE EXCEPTION 'invalid asset' USING ERRCODE='22023';END IF;
 ELSE
  IF NOT EXISTS(SELECT 1 FROM ecoon.equipment WHERE facility_id=p_facility AND id=p_asset) THEN RAISE EXCEPTION 'asset unavailable' USING ERRCODE='42501'; END IF;
 END IF;
 ref=CASE WHEN p_kind='repair' THEN pg_catalog.btrim(p_reference) WHEN p_kind='efficiency' THEN (clean->>'metric')||':'||(clean->>'basis') ELSE '' END;
 IF p_kind='repair' AND (ref IS NULL OR ref !~ '^[A-Za-z0-9_-]{1,60}$') THEN RAISE EXCEPTION 'repair reference required' USING ERRCODE='22023'; END IF;
 SELECT * INTO prev FROM ecoon.asset_journal_status WHERE facility_id=p_facility AND kind=p_kind AND asset_id IS NOT DISTINCT FROM p_asset AND observed_date=p_date AND reference=ref ORDER BY revision DESC LIMIT 1;
 IF prev.id IS DISTINCT FROM p_expected THEN RAISE EXCEPTION 'revision conflict' USING ERRCODE='40001'; END IF;
 IF prev.id IS NOT NULL AND (prev.state IS NULL OR prev.state='submitted') THEN RAISE EXCEPTION 'locked' USING ERRCODE='22023';END IF;
 IF prev.state IN ('draft','rejected') AND prev.author IS DISTINCT FROM actor THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 INSERT INTO ecoon.asset_journal_revision(facility_id,kind,asset_id,observed_date,reference,revision,parent_id,author,payload)
 VALUES(p_facility,p_kind,p_asset,p_date,ref,coalesce(prev.revision,0)+1,prev.id,actor,clean) RETURNING id INTO rid;
 INSERT INTO ecoon.asset_journal_event(revision_id,state,actor) VALUES(rid,'draft',actor);
 RETURN rid;
END $$;
CREATE FUNCTION ecoon_api.transition_asset_journal_v14(p_facility text,p_revision bigint,p_state text,p_reason text DEFAULT NULL)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=auth.uid(); member text; r record; newest bigint;
BEGIN
 IF actor IS NULL OR ecoon.member_role(p_facility) IS NULL THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('ecoon-admin:'||p_facility,0));
 member=ecoon.member_role(p_facility);
 SELECT * INTO r FROM ecoon.asset_journal_status WHERE facility_id=p_facility AND id=p_revision;
 IF r.id IS NULL THEN RAISE EXCEPTION 'record unavailable' USING ERRCODE='42501'; END IF;
 SELECT id INTO newest FROM ecoon.asset_journal_revision WHERE facility_id=p_facility AND kind=r.kind AND asset_id IS NOT DISTINCT FROM r.asset_id AND observed_date=r.observed_date AND reference=r.reference ORDER BY revision DESC LIMIT 1;
 IF newest IS DISTINCT FROM r.id THEN RAISE EXCEPTION 'revision conflict' USING ERRCODE='40001'; END IF;
 IF (member='editor' AND r.author=actor AND r.state='draft' AND p_state='submitted' OR member='reviewer' AND r.author<>actor AND r.state='submitted' AND p_state IN ('approved','rejected')) IS NOT TRUE THEN RAISE EXCEPTION 'transition denied' USING ERRCODE='42501'; END IF;
 IF pg_catalog.length(p_reason)>1000 OR (p_state='rejected' AND nullif(pg_catalog.btrim(p_reason),'') IS NULL) THEN RAISE EXCEPTION 'invalid reason' USING ERRCODE='22023'; END IF;
 INSERT INTO ecoon.asset_journal_event(revision_id,state,actor,reason) VALUES(r.id,p_state,actor,p_reason);
 RETURN r.id;
END $$;
CREATE FUNCTION ecoon_api.asset_journal_v14(p_facility text,p_year int,p_mode text)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path='' AS $$
DECLARE member text:=ecoon.member_role(p_facility); actor uuid:=auth.uid(); result jsonb;
BEGIN
 IF actor IS NULL OR member IS NULL THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF p_year IS NULL OR p_year NOT BETWEEN 2017 AND 2100 OR p_mode IS NULL OR p_mode NOT IN ('approved','work') THEN RAISE EXCEPTION 'invalid query' USING ERRCODE='22023'; END IF;
 IF p_mode='work' AND member NOT IN ('editor','reviewer') THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(q)-'author'-'facility_id' ORDER BY observed_date,id),'[]'::jsonb) INTO result
 FROM (SELECT DISTINCT ON (kind,coalesce(asset_id,''),observed_date,reference) *
 FROM ecoon.asset_journal_status
 WHERE facility_id=p_facility AND observed_date>=pg_catalog.make_date(p_year,1,1) AND observed_date<pg_catalog.make_date(p_year+1,1,1)
 AND (p_mode='approved' AND state='approved' OR p_mode='work')
 ORDER BY kind,coalesce(asset_id,''),observed_date,reference,revision DESC) q
 WHERE p_mode='approved' OR (member='editor' AND q.author=actor OR member='reviewer' AND q.state IN ('submitted','approved','rejected'));
 RETURN result;
END $$;
REVOKE ALL ON ecoon.asset_journal_revision,ecoon.asset_journal_event,ecoon.asset_journal_status FROM PUBLIC,anon,authenticated;
REVOKE ALL ON SEQUENCE ecoon.asset_journal_revision_id_seq,ecoon.asset_journal_event_id_seq FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION ecoon.asset_payload_v14(text,jsonb),ecoon_api.save_asset_journal_v14(text,text,text,date,text,jsonb,bigint),ecoon_api.transition_asset_journal_v14(text,bigint,text,text),ecoon_api.asset_journal_v14(text,int,text) FROM PUBLIC,anon,authenticated;
COMMIT;
