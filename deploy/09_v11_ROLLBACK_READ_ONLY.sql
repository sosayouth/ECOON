-- Immediate rollback for ECOON client privileges only; existing project schema settings unchanged.
BEGIN;
REVOKE USAGE ON SCHEMA ecoon_api FROM authenticated;
REVOKE EXECUTE ON FUNCTION ecoon_api.my_membership(text), ecoon_api.approved_report(text,int) FROM authenticated;
COMMIT;
