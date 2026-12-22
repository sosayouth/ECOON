import {PGlite} from '@electric-sql/pglite';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const db=new PGlite();
try{
 await db.exec("CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE SCHEMA auth; CREATE TABLE auth.users(id uuid PRIMARY KEY); CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$; GRANT USAGE ON SCHEMA auth TO anon,authenticated; GRANT EXECUTE ON FUNCTION auth.uid() TO anon,authenticated; CREATE SCHEMA sentinel; CREATE TABLE sentinel.service(n int); INSERT INTO sentinel.service VALUES(42);");
 for(const f of ['04_shared_project_LOCKED.sql','07_v10_LOCKED.sql','10_v13_WORKFLOW_LOCKED.sql','12_v14_ASSET_JOURNAL_LOCKED.sql','08_v11_READ_ONLY.sql']) await db.exec(await readFile(new URL('../deploy/'+f,import.meta.url),'utf8'));
 await db.exec("INSERT INTO ecoon.facility VALUES('real-fixture','existing synthetic fixture');");
 const result=await db.exec(await readFile(new URL('./v19_rollback_smoke.sql',import.meta.url),'utf8'));
 assert.ok(result.some(x=>x.rows?.some(r=>r.result?.startsWith('PASS:'))));
 assert.equal((await db.query('SELECT count(*)::int n FROM ecoon.facility')).rows[0].n,1);
 assert.equal((await db.query('SELECT count(*)::int n FROM ecoon.monthly_revision')).rows[0].n,0);
 assert.equal((await db.query('SELECT count(*)::int n FROM ecoon.asset_journal_revision')).rows[0].n,0);
 assert.equal((await db.query('SELECT n FROM sentinel.service')).rows[0].n,42);
 console.log('PASS V0.19 exact rollback-only script, no fixture data/grants persisted');
}finally{await db.close()}
