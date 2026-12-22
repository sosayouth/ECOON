"""Build a standalone offline V0.15 shell. Default uses only generated synthetic data.
Private mode must never be published. No external resource or live DB connection.
"""
import argparse,base64,hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).parent
def js(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
def script_hash(html):
    script=re.search(r'<script>(.*?)</script>',html,re.S).group(1)
    return "'sha256-"+base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()+"'"
def secure(html,hashes=None,parent=False):
    hashes=hashes or [script_hash(html)]
    csp="default-src 'none'; script-src "+" ".join(hashes)+"; style-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; "+("frame-src about: 'self'; " if parent else "frame-src 'none'; ")
    meta='<meta http-equiv="Content-Security-Policy" content="'+csp+'">'
    html=re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>','',html,count=1)
    return html.replace('<!-- CSP_V15 -->',meta,1) if '<!-- CSP_V15 -->' in html else html.replace('<head>','<head>'+meta,1)
def synthetic():
    monthly=[]
    for y in (2025,2026):
        for m in range(1,5):
            monthly.append({'year':y,'month':m,'electric':{'amount':10000*m,'quantity':10*m},'gas':{'amount':8000*m if m!=4 else None,'quantity':3*m if m!=4 else None},'water':{'amount':0 if m==1 else 1000*m if m<4 else None},'visits':100*m,'actual_days':20})
    equipment=[{'id':'DEMO-1','model':'가상 GHP','floor':'가상 구역','spaces':'시험 공간','connections':'모의 연결','hours':1000,'oil':None,'history':[{'date':'2025.01.02.','description':'가상 정기 점검'}]},{'id':'DEMO-2','model':'가상 EHP','floor':'가상 구역','spaces':'시험 공간','connections':'모의 연결','hours':1500,'oil':None,'history':[]}]
    rel={k:{'scatter':[{'hdd':i*10,'cdd':i*2,'visits':i*50,'quantity':i*5} for i in range(1,5)],'hdd_corr':1.0,'cdd_corr':1.0,'visits_raw':1.0} for k in ('electric','gas')}
    return monthly,equipment,[{'year':2027,'month':m,'electric':20000,'gas':12000,'water':2000} for m in range(1,13)],rel
def inject_final_render(html,needle,replacement):
    found=html.rfind(needle)
    assert found!=-1
    return html[:found]+replacement+html[found+len(needle):]
def build(private=False):
    if private:
        d=json.loads((ROOT/'data.json').read_text());a=json.loads((ROOT/'analytics_v05.json').read_text())
        monthly,equipment,forecast,rel=d['monthly'],d['equipment'],a['forecast'],a['relationships']
    else: monthly,equipment,forecast,rel=synthetic()
    source={'private':private,'monthly':[{'year':r['year'],'month':r['month'],'utility':{k:{'amount':r.get(k,{}).get('amount')} for k in ('electric','gas','water')},'visits':r.get('visits'),'actual_days':r.get('actual_days')} for r in monthly],'forecast':[{k:r[k] for k in ('year','month','electric','gas','water')} for r in forecast],'assets':{'count':len(equipment),'repairs':sum(len(a['history']) for a in equipment)}}
    dashboard=(ROOT/'web/dashboard_v12.html').read_text()
    assert 'const CONFIG={enabled:false,url:\'\',key:\'\'};' in dashboard
    dashboard=dashboard.replace('const PRIVATE_PREVIEW=null;','const PRIVATE_PREVIEW='+js({'monthly':monthly,'equipment':equipment,'forecast':forecast,'relationships':rel})+';',1)
    if not private:
        dashboard=dashboard.replace('비공개 검토용 · 실제 이전 자료(미승인) 및 잠정 예측. 공식 실적 또는 확정 예산이 아닙니다. 외부 배포 금지.','가상 예시자료 · 실제 기관 자료와 기상 관측값이 아닙니다.')
        dashboard=dashboard.replace('ERA5-Land 재분석·고지서 월별 자료 기반, 관측소 실측 아님.','가상 상관관계 예시 · 실제 기상 관측값 아님.').replace('내부 잠정 기준선 V0.5 · 확정 예산 아님. 단순 민감도 시나리오.','가상 예산 예시 · 실제 예측 금액 아님.')
    workflow=(ROOT/'web/workflow_v13.html').read_text()
    # Child emits only numeric approved monthly rows and pending count. No user/account/source strings.
    workflow=inject_final_render(workflow,';render();\n</script>',""" ;const originalRenderV15=render;render=function(){originalRenderV15();const rows=[...new Map(lab.rows.filter(r=>r.state==='approved').sort((a,b)=>a.rev-b.rev).map(r=>[r.year+'-'+r.month,r])).values()].map(r=>({year:r.year,month:r.month,utility:Object.fromEntries(K.map(k=>[k,{amount:r.utility[k].amount}])),visits:r.visits,actual_days:r.actual_days}));window.parent.postMessage({type:'ecoon-v15-workflow',rows,pending:lab.list().filter(r=>r.state==='submitted').length},'*')};render();
</script>""")
    if not private:
        workflow=workflow.replace('실제 108개월 자료는 여전히 미승인입니다.','이 화면에는 실제 이관자료가 포함되지 않습니다.')
    asset=(ROOT/'web/assets_v14.html').read_text()
    if private:asset=asset.replace('const PRIVATE_SOURCE=null;','const PRIVATE_SOURCE='+js(equipment)+';',1)
    asset=inject_final_render(asset,'renderAssets();formFields();renderJournal();renderSolar();\n</script>',"""const originalJournalV15=renderJournal;renderJournal=function(){originalJournalV15();window.parent.postMessage({type:'ecoon-v15-asset',count:logs.length},'*')};renderAssets();formFields();renderJournal();renderSolar();
</script>""")
    modules={k:secure(x) for k,x in {'analysis':dashboard,'workflow':workflow,'asset':asset}.items()}
    portal=(ROOT/'web/portal_v15.template.html').read_text().replace('__SOURCE_V15__',js(source)).replace('__MODULES_V15__',js(modules))
    return secure(portal,[script_hash(portal),*[script_hash(x) for x in modules.values()]],True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--private',action='store_true');args=p.parse_args()
    args.output.write_text(build(args.private))
