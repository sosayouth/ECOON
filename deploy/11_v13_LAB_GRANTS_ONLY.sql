-- Local PGlite laboratory ONLY. Never execute on hosted Supabase without separately approved access policy.
BEGIN;
GRANT EXECUTE ON FUNCTION ecoon_api.monthly_detail_v13(text,int,int),ecoon_api.save_monthly_batch_v13(text,jsonb),ecoon_api.transition_monthly_v13(text,bigint,text,text),ecoon_api.historical_batch_status(text),ecoon_api.historical_batch_detail(text,text),ecoon_api.review_historical_batch(text,text,text,int,text,text) TO authenticated;
COMMIT;
