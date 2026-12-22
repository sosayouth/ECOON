import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {createHash} from 'node:crypto';
const html=await readFile(new URL('../web/portal_v15.html',import.meta.url),'utf8'),script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const state=vm.runInNewContext(script.split('const $=id=>')[0]+'\n;({SOURCE,MODULES,summarize,selectMonths,cleanMonths,cleanTrial,cleanAsset,approvedLatest})');
const {SOURCE,MODULES,summarize,selectMonths,cleanMonths,cleanTrial,cleanAsset,approvedLatest}=state;
assert.equal(SOURCE.private,false);assert.equal(SOURCE.assets.count,2);assert.equal(SOURCE.monthly.length,8);
const rows=cleanMonths(SOURCE.monthly,2018,2026),a=selectMonths(rows,2026),s=summarize(a,selectMonths(rows,2025));
assert.equal(s.n,10);assert.equal(s.expected,36);assert.equal(s.by.water,5000);assert.equal(s.change,0);assert.equal(s.visitN,4);assert.equal(s.dayN,4);
assert.equal(summarize(selectMonths(rows,2027),selectMonths(rows,2026)).total,null);
assert.equal(summarize(selectMonths(rows,2026,1),selectMonths(rows,2025,1)).by.water,0);
const trial={year:2027,month:1,utility:{electric:{amount:100},gas:{amount:0},water:{amount:null}},visits:0,actual_days:0};
assert.equal(cleanTrial({type:'ecoon-v15-workflow',rows:[trial],pending:0}).rows[0].visits,0);
assert.equal(cleanTrial({type:'ecoon-v15-workflow',rows:[trial,trial],pending:0}),null);
assert.equal(cleanTrial({type:'ecoon-v15-workflow',rows:[{...trial,year:2026}],pending:0}),null);
assert.equal(cleanTrial({type:'ecoon-v15-workflow',rows:[{...trial,actual_days:40}],pending:0}),null);
assert.equal(cleanTrial({type:'ecoon-v15-workflow',rows:[{...trial,utility:{electric:{amount:-1}}}],pending:0}),null);
assert.equal(cleanAsset({type:'ecoon-v15-asset',count:1}).count,1);assert.equal(cleanAsset({type:'ecoon-v15-asset',count:-1}),null);
assert.equal(approvedLatest([{...trial,state:'approved',rev:1},{...trial,state:'draft',rev:2}])[0].rev,1);
assert.match(html,/connect-src 'none'/);assert.doesNotMatch(html,/allow-same-origin|allow-top-navigation|sb_publishable_[A-Za-z0-9]{10}/);
// Native submit must reach preventDefault handlers in both isolated input frames.
for(const id of ['f-workflow','f-asset']) {
  const frame=html.match(new RegExp('<iframe id="'+id+'"[^>]*>'))?.[0];
  assert.ok(frame?.includes('allow-forms'),id+' must permit local submit events');
}
assert.doesNotMatch(html.match(/<iframe id="f-analysis"[^>]*>/)[0],/allow-forms/);
assert.match(html,/form-action 'none'/);
for(const module of Object.values(MODULES))assert.match(module,/form-action 'none'/);
const hash=s=>"'sha256-"+createHash('sha256').update(s).digest('base64')+"'";
assert.ok(html.includes(hash(script)));
for(const [k,h] of Object.entries(MODULES)){const js=h.match(/<script>([\s\S]*?)<\/script>/)[1];new vm.Script(js);assert.ok(h.includes(hash(js)));assert.ok(html.includes(hash(js)));assert.match(h,/connect-src 'none'/);if(k==='analysis')assert.match(h,/enabled:false/)}
assert.match(MODULES.workflow,/ecoon-v15-workflow/);assert.match(MODULES.asset,/ecoon-v15-asset/);
console.log('PASS V0.15 portal isolated modules, computed coverage, zero/missing, paired comparison, approved-only revisions, safe messages, CSP hashes');
class Node{
 constructor(tag='div'){this.tagName=tag;this.children=[];this.style={};this.dataset={};this.value='';this.textContent='';this.hidden=false;this.attrs={};this.contentWindow={};}
 append(...a){this.children.push(...a);if(this.tagName==='select'&&!this.value&&a[0]?.value)this.value=a[0].value}
 replaceChildren(...a){this.children=[];if(this.tagName==='select')this.value='';this.append(...a)}
 setAttribute(k,v){this.attrs[k]=v}removeAttribute(k){delete this.attrs[k]}
}
const nodes={},get=id=>nodes[id]??=new Node(['scope','year','month'].includes(id)?'select':'div');
get('scope').value='history';get('year').value='2026';get('month').value='0';
const tabs=['home','analysis','workflow','asset'].map(page=>{const n=new Node('button');n.dataset.page=page;return n});let message;
const ctx={document:{getElementById:get,createElement:t=>new Node(t),querySelectorAll:s=>s==='[data-page]'?tabs:[]},window:{print(){},addEventListener:(n,f)=>{if(n==='message')message=f}}};
vm.runInNewContext(script,ctx);assert.equal(get('monthly').children.length,12);assert.match(get('kpis').children[0].children[2].textContent,/10\/36/);
tabs[2].onclick();assert.equal(get('workflow').hidden,false);assert.ok(get('f-workflow').srcdoc.includes('ecoon-v15-workflow'));
get('scope').value='lab';get('scope').onchange();assert.equal(get('kpis').children[0].children[1].textContent,'—');
const msg={origin:'null',data:{type:'ecoon-v15-workflow',rows:[trial],pending:1}};
message({...msg,source:{}});assert.equal(get('kpis').children[0].children[1].textContent,'—');
message({...msg,origin:'https://example.invalid',source:get('f-workflow').contentWindow});assert.equal(get('kpis').children[0].children[1].textContent,'—');
message({...msg,source:get('f-workflow').contentWindow});assert.equal(get('kpis').children[0].children[1].textContent,'100원');
tabs[0].onclick();assert.equal(get('home').hidden,false);
tabs[2].onclick();assert.equal(get('f-workflow').dataset.loaded,'1');assert.ok(get('f-workflow').srcdoc.includes('ecoon-v15-workflow'));
get('scope').value='history';get('scope').onchange();get('year').value='2026';get('year').onchange();assert.match(get('kpis').children[0].children[2].textContent,/10\/36/);
message({origin:'null',source:get('f-asset').contentWindow,data:{type:'ecoon-v15-asset',count:2}});assert.match(get('labstatus').textContent,/신규 설비 일지 2건/);
console.log('PASS V0.15 full shell DOM, navigation and exact-window message gating, no cross-scope inclusion');
// Run the actual embedded workflow bridge, exercising the same UI module's state.
const childNodes={},childGet=id=>childNodes[id]??=new Node();
childGet('role').value='editor';childGet('year').value='2027';childGet('month').value='1';
const emitted=[],childCtx={document:{getElementById:childGet,createElement:t=>new Node(t),querySelectorAll:()=>[]},Node,structuredClone,window:{parent:{postMessage:m=>emitted.push(m)}}};
const childScript=MODULES.workflow.match(/<script>([\s\S]*?)<\/script>/)[1];
const child=vm.runInNewContext(childScript+'\n;({lab,render,normalize})',childCtx);
const p=child.normalize({year:2027,month:1,electric_amount:100,water_amount:0,actual_days:2});
child.lab.save('editor',[{p,id:null}]);child.render();assert.equal(emitted.at(-1).rows.length,0);
child.lab.transition('editor',child.lab.latest(2027,1).id,'submitted');child.render();assert.equal(emitted.at(-1).pending,1);assert.equal(emitted.at(-1).rows.length,0);
child.lab.transition('reviewer',child.lab.latest(2027,1).id,'approved');child.render();assert.equal(emitted.at(-1).rows[0].utility.electric.amount,100);assert.equal(emitted.at(-1).pending,0);
child.lab.save('editor',[{p:{...p,utility:{...p.utility,electric:{...p.utility.electric,amount:200}}},id:child.lab.latest(2027,1).id}]);child.render();assert.equal(emitted.at(-1).rows[0].utility.electric.amount,100);
assert.equal(Object.hasOwn(emitted.at(-1).rows[0],'author'),false);
message({origin:'null',source:get('f-workflow').contentWindow,data:emitted.at(-1)});get('scope').value='lab';get('scope').onchange();assert.equal(get('kpis').children[0].children[1].textContent,'100원');
console.log('PASS V0.15 embedded workflow emits approved-only numeric summaries; new drafts preserve former approval');
