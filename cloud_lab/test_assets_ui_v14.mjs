import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import vm from 'node:vm';
const html=await readFile(new URL('../web/assets_v14.html',import.meta.url),'utf8'),script=html.split('<script>')[1].split('</script>')[0];
new vm.Script(script);
const {normalize,add,solarSummary,assetSummary,dateRaw}=vm.runInNewContext(script.split('const $=id=>')[0]+'\n;({normalize,add,solarSummary,assetSummary,dateRaw})');
const rows=[],ids=['a'],r=(kind,date,p)=>normalize({kind,date,source:'synthetic',asset:'a',...p},ids);
assert.equal(dateRaw('2026.02.28.'),'2026-02-28');assert.equal(dateRaw('2026.02.29.'),null);
assert.throws(()=>r('solar','2027-02-29',{generation:1}));assert.throws(()=>r('solar','2027-01-01',{generation:10,self_consumed:11}));assert.throws(()=>r('solar','2027-01-01',{generation:10,avoided_rate:10}));
add(rows,r('solar','2027-01-01',{generation:0,self_consumed:0,avoided_rate:100}));add(rows,r('solar','2027-01-02',{generation:100,self_consumed:80,avoided_rate:120}));add(rows,r('solar','2027-02-01',{generation:50}));
assert.throws(()=>add(rows,r('solar','2027-01-02',{generation:2})));
const s=solarSummary(rows,2027,1);assert.equal(s.generation,100);assert.equal(s.cost,9600);assert.equal(s.recorded,2);assert.equal(s.months[2],null);assert.equal(s.days,31);assert.equal(solarSummary(rows,2028,2).days,29);assert.equal(solarSummary(rows,2027,3).generation,null);
for(const [d,c,reset] of [['01',100,false],['02',120,false],['03',3,true],['04',10,false],['05',5,false]])add(rows,r('runtime','2027-01-'+d,{counter_hours:c,reset}));
add(rows,r('repair','2027-01-01',{reference:'R1',description:'test',cost:0}));add(rows,r('repair','2027-01-01',{reference:'R2',description:'test 2'}));assert.throws(()=>r('efficiency','2027-01-01',{rating:0,metric:'COP',basis:'rated'}));add(rows,r('efficiency','2027-01-01',{rating:3.5,metric:'COP',basis:'rated'}));
const a=assetSummary(rows,'a');assert.equal(a.hours,27);assert.equal(a.skipped,2);assert.equal(a.intervals,2);assert.equal(a.cost,0);assert.equal(a.costCount,1);assert.equal(a.repairs,2);assert.equal(a.eff,1);assert.equal(assetSummary(rows,'b').hours,null);
assert.match(html,/PRIVATE_SOURCE=null/);assert.match(html,/connect-src 'none'/);assert.doesNotMatch(html,/fetch\(|supabase\.co/);
console.log('PASS V0.14 offline solar coverage, zero/null, cost basis, date, duplicate, runtime reset, repair cost and efficiency separation');
// Full script wiring smoke with a minimal DOM. Actual browser rendering is separately required.
class Node {
 constructor(tag='div'){this.tagName=tag;this.children=[];this.style={};this.dataset={};this.value='';this.textContent='';this.hidden=false;this.attrs={}}
 append(...a){this.children.push(...a);if(this.tagName==='select'&&!this.value&&a[0]?.value)this.value=a[0].value}
 replaceChildren(...a){this.children=[];this.append(...a)}
 setAttribute(k,v){this.attrs[k]=v}
 querySelectorAll(){return this.children.flatMap(c=>c.children.filter(x=>['input','select','textarea'].includes(x.tagName)))}
}
const nodes={};const get=id=>nodes[id]??=(new Node(['asset','journalasset','kind','filteryear','smonth'].includes(id)?'select':'div'));
get('kind').value='solar';get('syear').value='2027';get('smonth').value='0';get('date').value='2027-01-01';
const tabs=['assets','solar','journal'].map(tab=>{const e=new Node('button');e.dataset.tab=tab;return e});
const ctx={document:{getElementById:get,createElement:tag=>new Node(tag),querySelectorAll:()=>tabs},window:{print(){}}};
vm.runInNewContext(script,ctx);
assert.equal(get('runtime').children.length,2);assert.equal(get('repairrank').children.length,2);assert.equal(get('bars').children.length,12);assert.equal(get('solarrows').children.length,0);assert.equal(get('checks').children.length,2);
tabs[1].onclick();assert.equal(get('solar').hidden,false);assert.equal(get('assets').hidden,true);
console.log('PASS V0.14 full script DOM smoke and navigation');
