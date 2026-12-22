"""Compile public synthetic portal only. Never read institutional files."""
from pathlib import Path
import re,json
from build_v15 import build,secure,script_hash,js
from analytics_v22 import demo_payload,demo_fixture,baseline,relationships
ROOT=Path(__file__).parent
def public_demo():
 # Build prior shell from its synthetic mode, then replace its data and add independent analysis.
 html=build(False);rows,weather=demo_fixture()
 match=re.search(r'const SOURCE=(.*?), MODULES=(.*?);\n',html)
 source=json.loads(match.group(1));modules=json.loads(match.group(2));assert source['private'] is False
 source['monthly']=[{'year':r['year'],'month':r['month'],'utility':{k:{'amount':r[k]['amount']} for k in ('electric','gas','water')},'visits':r['visits'],'actual_days':r['actual_days']} for r in rows]
 f={k:baseline(rows,2027,k) for k in ('electric','gas','water')}
 forecast=[{'year':2027,'month':i+1,**{k:round(f[k][i]['amount']) for k in f}} for i in range(12)]
 source['forecast']=forecast
 old=modules['analysis'];m=re.search(r'const PRIVATE_PREVIEW=(.*?);',old);data=json.loads(m.group(1));data['monthly']=rows;data['forecast']=forecast
 rel={}
 for k in ('electric','gas'):
  v=relationships(rows,k,weather);rel[k]={'scatter':[{'year':r['year'],'month':r['month'],'quantity':r[k]['quantity'],'visits':r['visits'],**weather[(r['year'],r['month'])]} for r in rows],'hdd_corr':v['hdd']['r'],'cdd_corr':v['cdd']['r'],'visits_raw':v['visits']['r']}
 data['relationships']=rel;old=old[:m.start(1)]+js(data)+old[m.end(1):];old=old.replace('내부 검토용 (미승인)','가상 예시자료').replace("textContent='내부 검토'","textContent='가상 체험'").replace('원본 설비 목록 및 누적 시간.','가상 설비 목록 및 가상 누적 시간.')
 modules['analysis']=secure(old)
 modules['budget']=secure((ROOT/'web/analytics_v22.template.html').read_text().replace('__DATA_V22__',js(demo_payload())))
 html=html[:match.start()]+f'const SOURCE={js(source)}, MODULES={js(modules)};\n'+html[match.end():]
 html=html.replace('V0.15 · 오프라인 통합 검증','V0.22 · 공개 체험').replace('가상자료 · 오프라인','가상자료 · 온라인 체험').replace('<option value="history">이전 자료 검토</option>','<option value="history">가상 예시자료</option>')
 html=html.replace('<button data-page="workflow">','<button data-page="budget"><span class="ico">▥</span>비용·예산 분석</button><button data-page="workflow">',1)
 html=html.replace('<section id="workflow" class="framewrap" hidden>','<section id="budget" class="framewrap" hidden><p class="frameintro muted">비용 변동, 예산 시나리오 및 태양광 절감 분석 · 가상 데이터</p><iframe id="f-budget" title="비용·예산 분석" class="moduleframe" sandbox="allow-scripts allow-modals" referrerpolicy="no-referrer"></iframe></section><section id="workflow" class="framewrap" hidden>',1)
 html=html.replace("['home','analysis','workflow','asset']","['home','analysis','budget','workflow','asset']")
 html=html.replace('Array.from({length:10},(_,i)=>2027-i)','[2026,2025]').replace('기존 설비 목록','가상 설비 목록').replace('기존 수리·정비 기록','가상 수리·정비 기록').replace('설비 원본은 검토용, 태양광·신규 일지는 가상 시험으로 분리합니다.','설비·태양광·신규 일지는 모두 가상 시험입니다.')
 return secure(html,[script_hash(html),*[script_hash(x) for x in modules.values()]],True)
if __name__=='__main__':
 import sys
 Path(sys.argv[1]).write_text(public_demo())
