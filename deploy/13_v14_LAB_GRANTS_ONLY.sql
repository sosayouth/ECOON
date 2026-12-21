-- PGlite local fixture only; never apply to hosted Supabase.
BEGIN;
GRANT EXECUTE ON FUNCTION ecoon_api.save_asset_journal_v14(text,text,text,date,text,jsonb,bigint),ecoon_api.transition_asset_journal_v14(text,bigint,text,text),ecoon_api.asset_journal_v14(text,int,text) TO authenticated;
COMMIT;
