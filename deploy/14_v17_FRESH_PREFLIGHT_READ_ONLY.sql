-- Fresh independent project only. Read-only metadata checks.
-- The caller MUST first verify the selected project ref using the control-plane
-- get_project/list_projects; never infer project identity from a SQL result.
SELECT
 (SELECT count(*) FROM pg_namespace WHERE nspname IN ('ecoon','ecoon_api')) AS existing_ecoon_schemas,
 (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')) AS public_relations,
 (SELECT count(*) FROM auth.users) AS existing_auth_users;
-- Continue only if all three counts are zero AND the independent target was verified.
-- If any count is nonzero, do not execute any installation SQL.
