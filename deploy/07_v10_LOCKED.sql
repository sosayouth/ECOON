-- ECO:ON V0.10. Shared project: only ECOON schemas, no public/API/auth change.
BEGIN;
SET LOCAL lock_timeout='2s';
SET LOCAL statement_timeout='30s';
CREATE TABLE ecoon.historical_review_event (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 facility_id text NOT NULL REFERENCES ecoon.facility(id),
 batch_id text NOT NULL REFERENCES ecoon.source_batch(id),
 batch_sha text NOT NULL,
 state text NOT NULL CHECK(state IN ('verified','approved','rejected')),
 actor uuid NOT NULL, month_count int NOT NULL CHECK(month_count>0),
 reason text NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 1000),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON ecoon.historical_review_event(facility_id,batch_id,id DESC);
CREATE TABLE ecoon.membership_event (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 facility_id text NOT NULL REFERENCES ecoon.facility(id), target_user uuid NOT NULL,
 old_role text, old_active boolean, new_role text NOT NULL, new_active boolean NOT NULL,
 actor uuid NOT NULL, reason text NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 1000),
 created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE ecoon.historical_review_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE ecoon.membership_event ENABLE ROW LEVEL SECURITY;
CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON ecoon.historical_review_event FOR EACH ROW EXECUTE FUNCTION ecoon.prevent_change();
CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON ecoon.membership_event FOR EACH ROW EXECUTE FUNCTION ecoon.prevent_change();
CREATE FUNCTION ecoon_api.my_membership(p_facility text) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT pg_catalog.jsonb_build_object('facility',facility_id,'role',role)
 FROM ecoon.membership WHERE facility_id=p_facility AND user_id=auth.uid() AND active
$$;
CREATE FUNCTION ecoon_api.set_membership(p_facility text,p_target uuid,p_role text,p_active boolean,p_reason text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=auth.uid(); oldrow record; eid bigint;
BEGIN
 IF actor IS NULL OR ecoon.member_role(p_facility) IS DISTINCT FROM 'admin' THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('ecoon-admin:'||p_facility,0));
 IF ecoon.member_role(p_facility) IS DISTINCT FROM 'admin' OR p_target IS NULL OR p_target=actor THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF p_role IS NULL OR p_role NOT IN ('viewer','editor','reviewer','admin') OR p_active IS NULL OR p_reason IS NULL OR pg_catalog.length(pg_catalog.btrim(p_reason)) NOT BETWEEN 1 AND 1000 THEN RAISE EXCEPTION 'invalid membership request' USING ERRCODE='22023'; END IF;
 IF NOT EXISTS(SELECT 1 FROM auth.users WHERE id=p_target) THEN RAISE EXCEPTION 'account unavailable' USING ERRCODE='22023'; END IF;
 SELECT * INTO oldrow FROM ecoon.membership WHERE facility_id=p_facility AND user_id=p_target;
 IF oldrow.user_id IS NOT NULL AND oldrow.role=p_role AND oldrow.active=p_active THEN RAISE EXCEPTION 'unchanged membership' USING ERRCODE='22023'; END IF;
 INSERT INTO ecoon.membership(facility_id,user_id,role,active) VALUES(p_facility,p_target,p_role,p_active)
 ON CONFLICT(facility_id,user_id) DO UPDATE SET role=excluded.role,active=excluded.active;
 INSERT INTO ecoon.membership_event(facility_id,target_user,old_role,old_active,new_role,new_active,actor,reason)
 VALUES(p_facility,p_target,oldrow.role,oldrow.active,p_role,p_active,actor,p_reason) RETURNING id INTO eid;
 RETURN eid;
END $$;
CREATE FUNCTION ecoon_api.historical_batch_status(p_facility text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path='' AS $$
DECLARE result jsonb; member text:=ecoon.member_role(p_facility);
BEGIN
 IF member IS NULL THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(q) ORDER BY q.batch_id),'[]'::jsonb) INTO result
 FROM (SELECT r.batch_id,b.sha256, count(*)::int AS month_count,
 count(*) FILTER (WHERE r.state='approved')::int AS approved_count,
 coalesce((SELECT e.state FROM ecoon.historical_review_event e WHERE e.facility_id=p_facility AND e.batch_id=r.batch_id ORDER BY e.id DESC LIMIT 1),'pending') AS review_state
 FROM ecoon.revision_status r JOIN ecoon.source_batch b ON b.id=r.batch_id
 WHERE r.facility_id=p_facility AND r.year BETWEEN 2017 AND 2026 GROUP BY r.batch_id,b.sha256) q;
 RETURN result;
END $$;
CREATE FUNCTION ecoon_api.historical_batch_detail(p_facility text,p_batch text) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path='' AS $$
DECLARE result jsonb; member text:=ecoon.member_role(p_facility);
BEGIN
 IF member IS NULL OR member NOT IN ('editor','reviewer') THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object('year',r.year,'month',r.month,'state',r.state,'operations',pg_catalog.to_jsonb(o)-'revision_id','utility',
 (SELECT pg_catalog.jsonb_agg(pg_catalog.to_jsonb(u)-'revision_id' ORDER BY u.kind) FROM ecoon.utility_item u WHERE u.revision_id=r.id)) ORDER BY r.year,r.month),'[]'::jsonb)
 INTO result FROM ecoon.revision_status r LEFT JOIN ecoon.operations_item o ON o.revision_id=r.id
 WHERE r.facility_id=p_facility AND r.batch_id=p_batch AND r.year BETWEEN 2017 AND 2026;
 RETURN result;
END $$;
CREATE FUNCTION ecoon_api.review_historical_batch(p_facility text,p_batch text,p_sha text,p_expected_count int,p_state text,p_reason text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=auth.uid(); member text; lastrow record; n int; bad int; eid bigint;
BEGIN
 member=ecoon.member_role(p_facility);
 IF actor IS NULL OR member IS NULL OR member NOT IN ('editor','reviewer') THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('ecoon-admin:'||p_facility,0));
 member=ecoon.member_role(p_facility);
 IF member IS NULL OR member NOT IN ('editor','reviewer') THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF p_reason IS NULL OR pg_catalog.length(pg_catalog.btrim(p_reason)) NOT BETWEEN 1 AND 1000 OR p_expected_count IS NULL OR p_expected_count<=0 OR p_sha IS NULL OR NOT EXISTS(SELECT 1 FROM ecoon.source_batch WHERE id=p_batch AND sha256=p_sha) THEN RAISE EXCEPTION 'invalid batch or verification evidence' USING ERRCODE='22023'; END IF;
 SELECT count(*)::int,count(*) FILTER(WHERE state IS DISTINCT FROM 'submitted' OR year NOT BETWEEN 2017 AND 2026 OR revision<>1)::int INTO n,bad
 FROM ecoon.revision_status WHERE facility_id=p_facility AND batch_id=p_batch;
 IF n<>p_expected_count OR bad<>0 THEN RAISE EXCEPTION 'batch count or state conflict' USING ERRCODE='40001'; END IF;
 SELECT * INTO lastrow FROM ecoon.historical_review_event WHERE facility_id=p_facility AND batch_id=p_batch ORDER BY id DESC LIMIT 1;
 IF member='editor' AND p_state='verified' AND (lastrow.id IS NULL OR lastrow.state='rejected') THEN NULL;
 ELSIF member='reviewer' AND p_state IN ('approved','rejected') AND lastrow.state='verified' AND lastrow.actor IS DISTINCT FROM actor AND lastrow.batch_sha=p_sha AND lastrow.month_count=n THEN NULL;
 ELSE RAISE EXCEPTION 'transition denied' USING ERRCODE='42501'; END IF;
 INSERT INTO ecoon.historical_review_event(facility_id,batch_id,batch_sha,state,actor,month_count,reason)
 VALUES(p_facility,p_batch,p_sha,p_state,actor,n,p_reason) RETURNING id INTO eid;
 IF p_state='approved' THEN
 INSERT INTO ecoon.status_event(revision_id,state,actor,reason)
 SELECT id,'approved',actor,p_reason FROM ecoon.monthly_revision WHERE facility_id=p_facility AND batch_id=p_batch;
 END IF;
 RETURN eid;
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA ecoon FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA ecoon FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ecoon,ecoon_api FROM PUBLIC,anon,authenticated;
REVOKE ALL ON SCHEMA ecoon,ecoon_api FROM PUBLIC,anon,authenticated;
COMMIT;
