-- Candidate only: no live execution or API permissions. All new endpoints remain locked.
BEGIN;
SET LOCAL lock_timeout='2s';
SET LOCAL statement_timeout='30s';
CREATE FUNCTION ecoon_api.monthly_detail_v13(p_facility text,p_year int,p_month int)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path='' AS $$
DECLARE r record; member text:=ecoon.member_role(p_facility); actor uuid:=auth.uid(); outrow jsonb;
BEGIN
 IF actor IS NULL OR member IS NULL OR member NOT IN ('editor','reviewer') THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF p_year IS NULL OR p_year NOT BETWEEN 2027 AND 2100 OR p_month IS NULL OR p_month NOT BETWEEN 1 AND 12 THEN RAISE EXCEPTION 'invalid period' USING ERRCODE='22023'; END IF;
 SELECT * INTO r FROM ecoon.revision_status WHERE facility_id=p_facility AND year=p_year AND month=p_month ORDER BY revision DESC LIMIT 1;
 IF r.id IS NULL THEN RETURN NULL; END IF;
 IF NOT (r.state='approved' OR (member='editor' AND r.created_by=actor) OR (member='reviewer' AND r.state IN ('submitted','rejected'))) THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 SELECT pg_catalog.jsonb_build_object('id',r.id,'revision',r.revision,'state',r.state,'year',r.year,'month',r.month,
 'operations',(SELECT pg_catalog.to_jsonb(o)-'revision_id' FROM ecoon.operations_item o WHERE revision_id=r.id),
 'utility',(SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(u)-'revision_id' ORDER BY kind),'[]'::jsonb) FROM ecoon.utility_item u WHERE revision_id=r.id),
 'reason',(SELECT reason FROM ecoon.status_event WHERE revision_id=r.id ORDER BY id DESC LIMIT 1))
 INTO outrow;
 RETURN outrow;
END $$;
-- All-or-nothing Excel staging. Limit to 12 months, reject duplicate periods, require explicit revision expectations.
-- No direct INSERT/UPDATE grants. Existing role admin lock serializes ECOON membership and write wrappers.
CREATE FUNCTION ecoon_api.save_monthly_batch_v13(p_facility text,p_rows jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE item jsonb; payload jsonb; n int; yr int; mo int; expectid bigint; ids jsonb:='[]'::jsonb; key text; seen text[]:=ARRAY[]::text[]; rid bigint;
BEGIN
 IF auth.uid() IS NULL OR ecoon.member_role(p_facility) IS DISTINCT FROM 'editor' THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('ecoon-admin:'||p_facility,0));
 IF ecoon.member_role(p_facility) IS DISTINCT FROM 'editor' THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 IF pg_catalog.jsonb_typeof(p_rows) IS DISTINCT FROM 'array' THEN RAISE EXCEPTION 'invalid batch' USING ERRCODE='22023'; END IF;
 n=pg_catalog.jsonb_array_length(p_rows);
 IF n NOT BETWEEN 1 AND 12 THEN RAISE EXCEPTION 'batch limit' USING ERRCODE='22023'; END IF;
 FOR item IN SELECT value FROM pg_catalog.jsonb_array_elements(p_rows) ORDER BY value->'payload'->>'year',value->'payload'->>'month' LOOP
  IF pg_catalog.jsonb_typeof(item) IS DISTINCT FROM 'object' OR NOT (item ? 'expected_revision') THEN RAISE EXCEPTION 'revision expectation required' USING ERRCODE='22023'; END IF;
  payload=item->'payload';
  yr=ecoon.input_number(payload,'year',true); mo=ecoon.input_number(payload,'month',true);
  IF yr IS NULL OR yr NOT BETWEEN 2027 AND 2100 OR mo IS NULL OR mo NOT BETWEEN 1 AND 12 THEN RAISE EXCEPTION 'invalid month' USING ERRCODE='22023'; END IF;
  key=yr||'-'||mo;
  IF key=ANY(seen) THEN RAISE EXCEPTION 'duplicate period' USING ERRCODE='22023'; END IF;
  seen=pg_catalog.array_append(seen,key);
  expectid=ecoon.input_number(item,'expected_revision',true);
  IF expectid=0 THEN RAISE EXCEPTION 'invalid revision expectation' USING ERRCODE='22023'; END IF;
  rid=ecoon_api.save_monthly_draft(p_facility,payload,expectid);
  ids=ids||pg_catalog.jsonb_build_array(pg_catalog.jsonb_build_object('year',yr,'month',mo,'id',rid));
 END LOOP;
 RETURN ids;
END $$;
CREATE FUNCTION ecoon_api.transition_monthly_v13(p_facility text,p_revision bigint,p_state text,p_reason text DEFAULT NULL)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
BEGIN
 IF auth.uid() IS NULL OR ecoon.member_role(p_facility) IS NULL THEN RAISE EXCEPTION 'access denied' USING ERRCODE='42501'; END IF;
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('ecoon-admin:'||p_facility,0));
 RETURN ecoon_api.transition_monthly(p_facility,p_revision,p_state,p_reason);
END $$;
REVOKE ALL ON FUNCTION ecoon_api.monthly_detail_v13(text,int,int),ecoon_api.save_monthly_batch_v13(text,jsonb),ecoon_api.transition_monthly_v13(text,bigint,text,text) FROM PUBLIC,anon,authenticated;
COMMIT;
