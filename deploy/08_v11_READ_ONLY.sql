-- Explicitly authorized limited read-only connection; no schema exposure config here.
BEGIN;
SET LOCAL lock_timeout='2s';
SET LOCAL statement_timeout='15s';
REVOKE ALL ON SCHEMA ecoon FROM PUBLIC,anon,authenticated;
REVOKE ALL ON SCHEMA ecoon_api FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ecoon,ecoon_api FROM PUBLIC,anon,authenticated;
GRANT USAGE ON SCHEMA ecoon_api TO authenticated;
GRANT EXECUTE ON FUNCTION ecoon_api.my_membership(text), ecoon_api.approved_report(text,int) TO authenticated;
COMMIT;
