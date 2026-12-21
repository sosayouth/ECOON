import {PGlite} from '@electric-sql/pglite';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const db=new PGlite();
try{
 await db.exec("CREATE ROLE anon NOLOGIN;CREATE ROLE authenticated NOLOGIN;CREATE SCHEMA auth;CREATE TABLE auth.users(id uuid PRIMARY KEY);CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;CREATE SCHEMA existing_lab;CREATE TABLE existing_lab.service(id int primary key, amount int);INSERT INTO existing_lab.service VALUES(1,100);");
 const get=async q=>Object.values((await db.query(q)).rows[0])[0];
 const before=await get("select count(*)::int from pg_trigger where tgrelid='auth.users'::regclass");
 await db.exec(await readFile(new URL('../deploy/04_shared_project_LOCKED.sql',import.meta.url),'utf8'));
 assert.equal(await get("select count(*)::int from pg_trigger where tgrelid='auth.users'::regclass"),before);
 assert.equal(await get("select amount from existing_lab.service"),100);
 assert.equal(await get("select count(*)::int from pg_constraint c join pg_class r on r.oid=c.conrelid join pg_namespace n on n.oid=r.relnamespace where n.nspname='ecoon' and c.contype='f' and c.confrelid='auth.users'::regclass"),0);
 assert.equal(await get("select has_schema_privilege('authenticated','ecoon_api','USAGE')"),false);
 assert.equal(await get("select has_schema_privilege('anon','ecoon_api','USAGE')"),false);
 assert.equal(await get("select count(*)::int from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname in ('ecoon','ecoon_api') and (has_function_privilege('authenticated',p.oid,'EXECUTE') or has_function_privilege('anon',p.oid,'EXECUTE'))"),0);
 assert.equal(await get("select count(*)::int from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='ecoon' and c.relkind='r' and c.relrowsecurity"),15);
 assert.equal(await get("select count(*)::int from ecoon.facility"),0);
 await db.exec('SET ROLE authenticated');
 await assert.rejects(db.query("select ecoon_api.approved_report('x',2027)"),e=>e.code==='42501');
 console.log('PASS locked staging: schema-only, no shared auth trigger, existing fixture unchanged, no client grants, all 15 base tables RLS, empty, RPC blocked');
}finally{await db.close()}
