// Offline-only fresh install, combined workflow and emergency permission rollback.
// No hosted URL, tokens, real identities, data, or network calls.
import {PGlite} from '@electric-sql/pglite';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import {identity} from './bootstrap.mjs';
const db=new PGlite();
const q=(s,a=[])=>db.query(s,a), v=async(s,a=[])=>Object.values((await q(s,a)).rows[0])[0];
const load=async f=>db.exec(await readFile(new URL('../deploy/'+f,import.meta.url),'utf8'));
const user=Array.from({length:5},(_,i)=>'00000000-0000-0000-0000-00000000000'+(i+1));
const as=i=>identity(db,'authenticated',user[i]);
const deny=(p,code='42501')=>assert.rejects(p,e=>e.code===code);
const funcs=role=>q("SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('ecoon','ecoon_api') AND has_function_privilege($1,p.oid,'EXECUTE') ORDER BY p.proname",[role]);
const base=['04_shared_project_LOCKED.sql','07_v10_LOCKED.sql','10_v13_WORKFLOW_LOCKED.sql','12_v14_ASSET_JOURNAL_LOCKED.sql'];
const reads=['approved_report','my_membership'];
const writes=['asset_journal_v14','historical_batch_detail','historical_batch_status','monthly_detail_v13','review_historical_batch','save_asset_journal_v14','save_monthly_batch_v13','transition_asset_journal_v14','transition_monthly_v13'];
const exact=async(role,names)=>assert.deepEqual((await funcs(role)).rows.map(r=>r.proname),[...names].sort());
const report=()=>v("SELECT ecoon_api.approved_report('demo-a',2027)");
const solar=()=>v("SELECT ecoon_api.asset_journal_v14('demo-a',2027,'approved')");
const monthly=()=>v("SELECT ecoon_api.save_monthly_batch_v13('demo-a',$1::jsonb)",[JSON.stringify([{payload:{year:2027,month:1,utility:{electric:{amount:120000,quantity:500},gas:{amount:0},water:{}}},expected_revision:null}])]);
const solarSave=()=>v("SELECT ecoon_api.save_asset_journal_v14('demo-a','solar',NULL,'2027-01-01','',$1::jsonb,NULL)",[JSON.stringify({source:'synthetic',generation:120,self_consumed:100,avoided_rate:150})]);
const mt=(id,state)=>v("SELECT ecoon_api.transition_monthly_v13('demo-a',$1,$2,NULL)",[id,state]);
const st=(id,state)=>v("SELECT ecoon_api.transition_asset_journal_v14('demo-a',$1,$2,NULL)",[id,state]);
try{
 await db.exec("CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE SCHEMA auth; CREATE TABLE auth.users(id uuid PRIMARY KEY); CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$; CREATE SCHEMA sentinel; CREATE TABLE sentinel.service(n int); INSERT INTO sentinel.service VALUES(42);");
 assert.equal(await v("SELECT count(*)::int FROM pg_namespace WHERE nspname IN ('ecoon','ecoon_api')"),0);
 for(const f of base)await load(f);
 assert.equal(await v("SELECT count(*)::int FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='ecoon' AND c.relkind='r'"),19);
 assert.equal(await v("SELECT count(*)::int FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='ecoon' AND c.relkind='r' AND NOT c.relrowsecurity"),0);
 for(const role of ['anon','authenticated']){
  await exact(role,[]);
  assert.equal(await v("SELECT count(*)::int FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='ecoon' AND c.relkind IN ('r','v') AND has_table_privilege($1,c.oid,'SELECT,INSERT,UPDATE,DELETE')",[role]),0);
  assert.equal(await v("SELECT has_schema_privilege($1,'ecoon','USAGE')",[role]),false);
 }
 assert.equal(await v('SELECT count(*)::int FROM ecoon.facility'),0);
 console.log('PASS V0.17 empty fresh install: 19 RLS tables, no anon/authenticated privileges');
 await db.exec("INSERT INTO ecoon.facility VALUES('demo-a','Synthetic A'),('demo-b','Synthetic B')");
 for(const [i,role] of ['editor','reviewer','viewer','admin','editor'].entries()){
  await q('INSERT INTO auth.users VALUES($1)',[user[i]]);
  await q('INSERT INTO ecoon.membership VALUES($1,$2,$3,true)',[i===4?'demo-b':'demo-a',user[i],role]);
 }
 await load('08_v11_READ_ONLY.sql');
 await exact('anon',[]);await exact('authenticated',reads);
 await as(0);assert.equal((await report()).length,0);await deny(monthly());await deny(solarSave());
 await identity(db,'postgres');await load('11_v13_LAB_GRANTS_ONLY.sql');await load('13_v14_LAB_GRANTS_ONLY.sql');
 await exact('anon',[]);await exact('authenticated',[...reads,...writes]);
 await as(0);await monthly();const m=await v("SELECT ecoon_api.monthly_detail_v13('demo-a',2027,1)");
 const s=await solarSave();await deny(mt(m.id,'approved'));await deny(st(s,'approved'));
 assert.equal((await report()).length,0);assert.equal((await solar()).length,0);
 await mt(m.id,'submitted');await st(s,'submitted');
 await as(1);await mt(m.id,'approved');await st(s,'approved');
 await as(2);assert.equal((await report()).length,1);assert.equal((await solar())[0].payload.generation,120);
 await deny(monthly());await deny(solarSave());
 await as(3);await deny(monthly());await deny(solarSave());
 await as(4);await deny(report());await deny(solar());
 await identity(db,'anon');await deny(report());await deny(solar());
 console.log('PASS V0.17 both workflow APIs together: separate approval, viewer, admin, cross-facility, anon');
 await identity(db,'postgres');await q("UPDATE ecoon.membership SET active=false WHERE user_id=$1",[user[2]]);
 await as(2);await deny(report());await deny(solar());
 await identity(db,'postgres');await load('08_v11_READ_ONLY.sql');
 await exact('anon',[]);await exact('authenticated',reads);
 await as(0);assert.equal((await report()).length,1);await deny(monthly());await deny(solarSave());await deny(solar());
 await identity(db,'postgres');assert.equal(await v('SELECT count(*)::int FROM ecoon.asset_journal_revision'),1);
 assert.equal(await v('SELECT n FROM sentinel.service'),42);
 assert.equal(await v('SELECT count(*)::int FROM auth.users'),5);
 console.log('PASS V0.17 permission rollback: history retained, both write APIs closed, unrelated schema unchanged');
}finally{await db.close()}
