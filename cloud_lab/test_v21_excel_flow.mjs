import {PGlite} from '@electric-sql/pglite';
import {readFile} from 'node:fs/promises';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
import {identity} from './bootstrap.mjs';
const data=JSON.parse(execFileSync('python',['-c','import json;from test_monthly_v21 import fixture_payload;print(json.dumps(fixture_payload()))'],{encoding:'utf8'}));
const db=new PGlite(),E='f2100000-0000-4000-8000-000000000001',R='f2100000-0000-4000-8000-000000000002',V='f2100000-0000-4000-8000-000000000003';
const q=(s,a=[])=>db.query(s,a),one=async(s,a=[])=>Object.values((await q(s,a)).rows[0])[0],as=u=>identity(db,'authenticated',u),load=async f=>db.exec(await readFile(new URL('../deploy/'+f,import.meta.url),'utf8'));
const save=rows=>one("SELECT ecoon_api.save_monthly_batch_v13('test',$1::jsonb)",[JSON.stringify(rows)]),report=()=>one("SELECT ecoon_api.approved_report('test',2027)"),transition=(id,state,reason=null)=>one("SELECT ecoon_api.transition_monthly_v13('test',$1,$2,$3)",[id,state,reason]);
try{
 await db.exec("CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE SCHEMA auth; CREATE TABLE auth.users(id uuid PRIMARY KEY); CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$; CREATE SCHEMA other_service; CREATE TABLE other_service.sentinel(n int); INSERT INTO other_service.sentinel VALUES(42);");
 for(const f of ['04_shared_project_LOCKED.sql','07_v10_LOCKED.sql','08_v11_READ_ONLY.sql','10_v13_WORKFLOW_LOCKED.sql'])await load(f);
 await db.exec("INSERT INTO ecoon.facility VALUES('test','Synthetic facility');");
 for(const [u,role] of [[E,'editor'],[R,'reviewer'],[V,'viewer']]){await q('INSERT INTO auth.users VALUES($1)',[u]);await q("INSERT INTO ecoon.membership VALUES('test',$1,$2,true)",[u,role])}
 await as(E);await assert.rejects(save(data.batch),e=>e.code==='42501');await identity(db,'postgres');await load('11_v13_LAB_GRANTS_ONLY.sql');
 await as(E);const bad=structuredClone(data.batch);bad[1].payload.utility.water.amount=-1;await assert.rejects(save(bad),e=>e.code==='22023');assert.equal(await one("SELECT ecoon_api.monthly_detail_v13('test',2027,1)"),null);
 const ids=await save(data.batch);assert.equal(ids.length,2);assert.deepEqual(await report(),[]);await assert.rejects(save(data.batch),e=>e.code==='40001');
 await transition(ids[0].id,'submitted');await assert.rejects(transition(ids[0].id,'approved'),e=>e.code==='42501');await as(R);await transition(ids[0].id,'rejected','Synthetic bill check');await as(E);
 const revised=structuredClone(data.batch[0]);revised.expected_revision=ids[0].id;revised.payload.utility.electric.amount=125000;const next=(await save([revised]))[0].id;await transition(next,'submitted');await transition(ids[1].id,'submitted');await as(R);await transition(next,'approved');await transition(ids[1].id,'approved');await as(V);const rows=await report();assert.equal(rows.length,2);
 const elec=rows[0].utility.find(x=>x.kind==='electric'),gas=rows[0].utility.find(x=>x.kind==='gas'),water=rows[0].utility.find(x=>x.kind==='water');assert.equal(elec.amount,125000);assert.equal(elec.quantity,500);assert.equal(elec.amount/elec.quantity,250);assert.equal(elec.official_tariff,undefined);assert.equal(gas.amount,0);assert.equal(water.amount,null);assert.equal(rows[0].visits,300);assert.equal(rows[0].actual_days,25);
 await as(R);const detail=await one("SELECT ecoon_api.monthly_detail_v13('test',2027,1)");const detailElectric=detail.utility.find(x=>x.kind==='electric');assert.equal(detailElectric.official_tariff,150);assert.equal(detailElectric.effective_rate,250);await identity(db,'postgres');assert.equal(await one("SELECT count(*)::int FROM ecoon.status_event WHERE state='rejected'"),1);assert.equal(await one("SELECT count(*)::int FROM ecoon.monthly_revision"),3);assert.equal(await one("SELECT n FROM other_service.sentinel"),42);await load('08_v11_READ_ONLY.sql');await as(E);await assert.rejects(save(data.batch),e=>e.code==='42501');
 console.log('PASS V0.21 real XLSX parser to SQL draft, rejection, revision, approval, report, and re-lock (synthetic only)');
}finally{await db.close()}
