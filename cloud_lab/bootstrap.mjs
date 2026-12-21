import { PGlite } from '@electric-sql/pglite';
import { readFile } from 'node:fs/promises';
const here=new URL('../',import.meta.url);
export async function createLab(){
 const db=new PGlite();
 // A local stub of Supabase Auth for SQL-level verification only. Never use this setup on Supabase.
 await db.exec("CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE SCHEMA auth; CREATE TABLE auth.users(id uuid PRIMARY KEY); CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$; GRANT USAGE ON SCHEMA auth TO authenticated,anon; GRANT EXECUTE ON FUNCTION auth.uid() TO authenticated,anon;");
 for(const file of ['db/postgres_draft.sql','deploy/02_read_rpc_REVIEW_ONLY.sql','deploy/03_monthly_rpc_REVIEW_ONLY.sql']){
  await db.exec(await readFile(new URL(file,here),'utf8'));
 }
 return db;
}
export async function identity(db,role,uid=''){
 if(!['postgres','anon','authenticated'].includes(role))throw Error('invalid lab role');
 await db.exec('RESET ROLE');
 await db.query("SELECT set_config('request.jwt.claim.sub',$1,false)",[uid]);
 if(role!=='postgres')await db.exec('SET ROLE '+role);
}
