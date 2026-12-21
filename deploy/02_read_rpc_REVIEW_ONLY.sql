-- Optional isolated-test stage. NEVER apply against the existing production project.
-- Requires inspected dedicated test project and verified migration 01.
-- This only reads approved monthly utility amounts and operations, not drafts, users, or account credentials.
BEGIN;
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
GRANT USAGE ON SCHEMA ecoon_api TO authenticated;
GRANT EXECUTE ON FUNCTION ecoon_api.approved_report(text,int) TO authenticated;
-- Do not add ecoon_api to exposed schemas until two-facility authorization tests pass.
COMMIT;
