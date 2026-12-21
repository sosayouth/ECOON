-- V0.8: isolated PostgreSQL validation. Do not execute in a live shared project before approval.
BEGIN;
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
GRANT EXECUTE ON FUNCTION ecoon_api.save_monthly_draft(text,jsonb,bigint),ecoon_api.transition_monthly(text,bigint,text,text),ecoon_api.review_queue(text,int) TO authenticated;
-- API schema still NOT added to exposed schemas. Actual Supabase JWT and multi-session tests remain mandatory.
COMMIT;
