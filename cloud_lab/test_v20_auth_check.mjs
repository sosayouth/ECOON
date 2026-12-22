import {readFile} from 'node:fs/promises';import vm from 'node:vm';import assert from 'node:assert/strict';
const h=await readFile(new URL('../web/auth_check_v20.html',import.meta.url),'utf8'),raw=h.match(/<script>([\s\S]*?)<\/script>/)[1];
let nodes,calls,mode,role,uid,delayed;
const $=id=>nodes[id]??={value:'',textContent:'',disabled:false,hidden:false};
function boot(live=true){
 nodes={};calls=[];mode='ok';role='admin';uid='demo-user';delayed=null;
 const ctx={document:{getElementById:$},URL,AbortSignal,Date,setTimeout:()=>1,clearTimeout(){},fetch:async(url,opts)=>{calls.push([url,opts]);let data;
 if(url.includes('/token?'))data={access_token:'synthetic-token',expires_in:3600,user:{id:'demo-user'}};
 else if(url.endsWith('/user'))data={id:uid};else if(url.endsWith('my_membership'))data=role?{facility:'sosa',role}:null;
 else if(url.endsWith('approved_report')){if(mode==='delay')await new Promise(resolve=>delayed=resolve);data=mode==='bad'?[{year:2025,month:1}]:mode==='dup'?[{year:2026,month:1},{year:2026,month:1}]:mode==='one'?[{year:2026,month:1,utility:[{amount:123456789}]}]:[];}
 else throw Error('unexpected endpoint');
 return {ok:mode!=='failed',json:async()=>data}}};
 const code=live?raw.replace("enabled:false,url:'',key:''","enabled:true,url:'https://synthetic.supabase.co',key:'sb_publishable_synthetic'"):raw;
 vm.runInNewContext(code,ctx);
}
const login=async()=>{$('email').value='example@invalid.test';$('password').value='sample';await $('form').onsubmit({preventDefault(){}})};
boot(false);await login();assert.equal(calls.length,0);assert.equal($('signin').disabled,true);
boot();await login();assert.equal($('result').hidden,false);assert.equal($('membership').textContent,'관리자');assert.equal($('report').textContent,'0개월');assert.equal($('password').value,'');assert.equal(calls.length,4);assert.equal(calls[1][1].method,'GET');assert.ok(!('Content-Profile'in calls[1][1].headers));assert.equal(calls[2][1].headers['Content-Profile'],'ecoon_api');
$('logout').onclick();assert.equal($('result').hidden,true);assert.equal($('membership').textContent,'—');assert.equal($('report').textContent,'—');
boot();uid='other';await login();assert.equal(calls.length,2);assert.equal($('result').hidden,true);
boot();role=null;await login();assert.equal(calls.length,3);assert.equal($('result').hidden,true);
for(const bad of ['bad','dup','failed']){boot();mode=bad;await login();assert.equal($('result').hidden,true)}
boot();mode='one';await login();assert.equal($('report').textContent,'1개월');assert.ok(!JSON.stringify(nodes).includes('123456789'));
boot();mode='delay';const p=login();for(let i=0;i<30&&!delayed;i++)await Promise.resolve();assert.ok(delayed);$('logout').onclick();delayed();await p;assert.equal($('result').hidden,true);
assert.doesNotMatch(raw,/localStorage|sessionStorage|refresh_token|service_role/);
console.log('PASS V0.20 login token, server identity, membership, report count, fail closed, stale response and memory clear');
