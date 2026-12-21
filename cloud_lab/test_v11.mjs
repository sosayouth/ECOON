import {PGlite} from '@electric-sql/pglite';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import {identity} from './bootstrap.mjs';
const db=new PGlite();
const uid='00000000-0000-0000-0000-000000000001', stranger='00000000-0000-0000-0000-000000000002';
const q=(s,a=[])=>db.query(s,a), v=async(s,a=[])=>Object.values((await q(s,a)).rows[0])[0];
const deny=(s,a=[])=>assert.rejects(q(s,a),e=>e.code==='42501');
try{
 await db.exec("CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE SCHEMA auth; CREATE TABLE auth.users(id uuid PRIMARY KEY); CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$; CREATE SCHEMA existing_lab; CREATE TABLE existing_lab.service(id int); INSERT INTO existing_lab.service VALUES(42);");
 for(const f of ['04_shared_project_LOCKED.sql','07_v10_LOCKED.sql','08_v11_READ_ONLY.sql']) await db.exec(await readFile(new URL('../deploy/'+f,import.meta.url),'utf8'));
 await db.exec("INSERT INTO ecoon.facility VALUES('a','A'),('b','B'); INSERT INTO ecoon.source_batch(id,description,sha256) VALUES('x','synthetic','x'); INSERT INTO ecoon.monthly_revision(facility_id,year,month,revision,batch_id) VALUES('a',2025,1,1,'x'),('a',2025,2,1,'x'),('b',2025,1,1,'x'); INSERT INTO ecoon.status_event(revision_id,state) SELECT id,CASE WHEN month=1 THEN 'approved' ELSE 'submitted' END FROM ecoon.monthly_revision;");
 await q("INSERT INTO auth.users VALUES($1),($2)",[uid,stranger]);await q("INSERT INTO ecoon.membership VALUES('a',$1,'admin',true)",[uid]);
 assert.equal(await v("SELECT count(*)::int FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('ecoon','ecoon_api') AND has_function_privilege('authenticated',p.oid,'EXECUTE')"),2);
 assert.equal(await v("SELECT count(*)::int FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('ecoon','ecoon_api') AND has_function_privilege('anon',p.oid,'EXECUTE')"),0);
 assert.equal(await v("SELECT has_schema_privilege('authenticated','ecoon','USAGE')"),false);
 await identity(db,'anon');await deny("SELECT ecoon_api.my_membership('a')");
 await identity(db,'authenticated',stranger);assert.equal(await v("SELECT ecoon_api.my_membership('a')"),null);await deny("SELECT ecoon_api.approved_report('a',2025)");
 await identity(db,'authenticated',uid);assert.equal((await v("SELECT ecoon_api.my_membership('a')")).role,'admin');assert.equal((await v("SELECT ecoon_api.approved_report('a',2025)")).length,1);
 assert.equal(await v("SELECT ecoon_api.my_membership('b')"),null);await deny("SELECT ecoon_api.approved_report('b',2025)");
 for(const sql of ["SELECT * FROM ecoon.monthly_revision","SELECT ecoon_api.review_queue('a',2025)","SELECT ecoon_api.historical_batch_status('a')","SELECT ecoon_api.historical_batch_detail('a','x')","SELECT ecoon_api.save_monthly_draft('a','{}',null)","SELECT ecoon_api.transition_monthly('a',1,'approved',null)","SELECT ecoon_api.review_historical_batch('a','x','x',1,'approved','x')","SELECT ecoon_api.set_membership('a',null,'admin',true,'x')"])await deny(sql);
 await identity(db,'postgres');await db.exec("UPDATE ecoon.membership SET active=false");await identity(db,'authenticated',uid);assert.equal(await v("SELECT ecoon_api.my_membership('a')"),null);await deny("SELECT ecoon_api.approved_report('a',2025)");
 await identity(db,'postgres');await db.exec(await readFile(new URL('../deploy/09_v11_ROLLBACK_READ_ONLY.sql',import.meta.url),'utf8'));await identity(db,'authenticated',uid);await deny("SELECT ecoon_api.my_membership('a')");
 await identity(db,'postgres');assert.equal(await v("SELECT id FROM existing_lab.service"),42);assert.equal(await v("SELECT count(*)::int FROM auth.users"),2);
 console.log('PASS V0.11: exactly two authenticated read RPCs; anonymous/stranger/cross-facility/write/direct data/revocation/rollback denied');
}finally{await db.close()}
