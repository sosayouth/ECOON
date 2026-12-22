-- Explicitly approved live ECO:ON rollback-only SQL trial. Never persist test grants or rows.
-- Only use on the verified intended project; no auth.users or unrelated schema writes.
-- Identity claims are synthetic SQL session settings, NOT real JWT. Sequence values may be consumed.
BEGIN;
SET LOCAL lock_timeout='2s';
SET LOCAL statement_timeout='20s';
DO $trial$
DECLARE
 a constant text := 'ecoon-v19-test-a';
 b constant text := 'ecoon-v19-test-b';
 editor constant uuid := 'd1900000-0000-4000-8000-000000000001';
 reviewer constant uuid := 'd1900000-0000-4000-8000-000000000002';
 viewer constant uuid := 'd1900000-0000-4000-8000-000000000003';
 outsider constant uuid := 'd1900000-0000-4000-8000-000000000004';
 m bigint; s bigint; j jsonb;
 batch constant jsonb := '[{"payload":{"year":2027,"month":1,"utility":{"electric":{"amount":120000,"quantity":500},"gas":{"amount":0},"water":{}}},"expected_revision":null}]';
 solar constant jsonb := '{"source":"SYNTHETIC ONLY","generation":120,"self_consumed":100,"avoided_rate":150}';
BEGIN
 IF EXISTS(SELECT 1 FROM ecoon.facility WHERE id IN (a,b)) OR EXISTS(SELECT 1 FROM ecoon.membership WHERE user_id IN (editor,reviewer,viewer,outsider)) THEN
  RAISE EXCEPTION 'test identifiers already in use';
 END IF;
 IF (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('ecoon','ecoon_api') AND has_function_privilege('authenticated',p.oid,'EXECUTE'))<>2 THEN
  RAISE EXCEPTION 'unexpected initial grants';
 END IF;
 BEGIN
  INSERT INTO ecoon.facility(id,name) VALUES(a,'SYNTHETIC TEST A'),(b,'SYNTHETIC TEST B');
  INSERT INTO ecoon.membership(facility_id,user_id,role,active) VALUES(a,editor,'editor',true),(a,reviewer,'reviewer',true),(a,viewer,'viewer',true),(b,outsider,'editor',true);
  -- Six grants are inside this subtransaction only; invisible to other sessions.
  GRANT EXECUTE ON FUNCTION ecoon_api.monthly_detail_v13(text,int,int),ecoon_api.save_monthly_batch_v13(text,jsonb),ecoon_api.transition_monthly_v13(text,bigint,text,text),ecoon_api.save_asset_journal_v14(text,text,text,date,text,jsonb,bigint),ecoon_api.transition_asset_journal_v14(text,bigint,text,text),ecoon_api.asset_journal_v14(text,int,text) TO authenticated;
  SET LOCAL ROLE authenticated;
  PERFORM set_config('request.jwt.claim.sub',editor::text,true);
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',editor,'role','authenticated')::text,true);
  IF auth.uid() IS DISTINCT FROM editor THEN RAISE EXCEPTION 'editor assertion'; END IF;
  j:=ecoon_api.save_monthly_batch_v13(a,batch); m:=(j->0->>'id')::bigint;
  s:=ecoon_api.save_asset_journal_v14(a,'solar',NULL,'2027-01-01','',solar,NULL);
  IF m IS NULL OR s IS NULL OR jsonb_array_length(ecoon_api.approved_report(a,2027))<>0 OR jsonb_array_length(ecoon_api.asset_journal_v14(a,2027,'approved'))<>0 THEN RAISE EXCEPTION 'draft not isolated'; END IF;
  BEGIN PERFORM ecoon_api.transition_monthly_v13(a,m,'approved',NULL); RAISE EXCEPTION 'self approval succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN PERFORM ecoon_api.transition_asset_journal_v14(a,s,'approved',NULL); RAISE EXCEPTION 'asset self approval succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  PERFORM ecoon_api.transition_monthly_v13(a,m,'submitted',NULL);
  PERFORM ecoon_api.transition_asset_journal_v14(a,s,'submitted',NULL);
  PERFORM set_config('request.jwt.claim.sub',reviewer::text,true);
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',reviewer,'role','authenticated')::text,true);
  IF auth.uid() IS DISTINCT FROM reviewer THEN RAISE EXCEPTION 'reviewer assertion'; END IF;
  PERFORM ecoon_api.transition_monthly_v13(a,m,'approved',NULL);
  PERFORM ecoon_api.transition_asset_journal_v14(a,s,'approved',NULL);
  PERFORM set_config('request.jwt.claim.sub',viewer::text,true);
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',viewer,'role','authenticated')::text,true);
  j:=ecoon_api.approved_report(a,2027);
  IF jsonb_array_length(j)<>1 OR NOT EXISTS(SELECT 1 FROM jsonb_array_elements(j->0->'utility') u WHERE u->>'kind'='electric' AND (u->>'amount')::bigint=120000) THEN RAISE EXCEPTION 'approved report mismatch'; END IF;
  j:=ecoon_api.asset_journal_v14(a,2027,'approved');
  IF jsonb_array_length(j)<>1 OR (j->0->'payload'->>'generation')::numeric IS DISTINCT FROM 120 THEN RAISE EXCEPTION 'solar report mismatch'; END IF;
  BEGIN PERFORM ecoon_api.save_monthly_batch_v13(a,batch); RAISE EXCEPTION 'viewer write succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN PERFORM ecoon_api.save_asset_journal_v14(a,'solar',NULL,'2027-01-02','',solar,NULL); RAISE EXCEPTION 'viewer asset write succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  PERFORM set_config('request.jwt.claim.sub',outsider::text,true);
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',outsider,'role','authenticated')::text,true);
  BEGIN PERFORM ecoon_api.approved_report(a,2027); RAISE EXCEPTION 'cross facility read succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN PERFORM ecoon_api.save_monthly_batch_v13(a,batch); RAISE EXCEPTION 'cross facility write succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN PERFORM ecoon_api.asset_journal_v14(a,2027,'approved'); RAISE EXCEPTION 'cross facility asset read succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
  SET LOCAL ROLE anon;
  PERFORM set_config('request.jwt.claim.sub','',true);
  PERFORM set_config('request.jwt.claims','{"role":"anon"}',true);
  BEGIN PERFORM ecoon_api.approved_report(a,2027); RAISE EXCEPTION 'anon read succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN PERFORM ecoon_api.save_monthly_batch_v13(a,batch); RAISE EXCEPTION 'anon write succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
  UPDATE ecoon.membership SET active=false WHERE facility_id=a AND user_id=viewer;
  SET LOCAL ROLE authenticated;
  PERFORM set_config('request.jwt.claim.sub',viewer::text,true);
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',viewer,'role','authenticated')::text,true);
  BEGIN PERFORM ecoon_api.approved_report(a,2027); RAISE EXCEPTION 'revoked member read succeeded'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
  -- Deliberate rollback of all rows and test grants, even if the transaction wrapper were changed.
  RAISE EXCEPTION USING ERRCODE='ZX019',MESSAGE='ECOON V19 successful rollback sentinel';
 EXCEPTION WHEN SQLSTATE 'ZX019' THEN
  IF SQLERRM<>'ECOON V19 successful rollback sentinel' THEN RAISE; END IF;
 END;
 IF EXISTS(SELECT 1 FROM ecoon.facility WHERE id IN (a,b))
 OR EXISTS(SELECT 1 FROM ecoon.membership WHERE user_id IN (editor,reviewer,viewer,outsider))
 OR (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('ecoon','ecoon_api') AND has_function_privilege('authenticated',p.oid,'EXECUTE'))<>2 THEN
  RAISE EXCEPTION 'post rollback guard failed';
 END IF;
END
$trial$;
SELECT 'PASS: monthly + solar workflow, role separation, denied access, rollback' AS result;
ROLLBACK;
