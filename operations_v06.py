"""Transparent operational review. Flags are screening prompts, not equipment fault diagnoses."""
import statistics as st,math,json
from collections import defaultdict
KINDS=('electric','gas','water')
LABEL={'electric':'전기','gas':'도시가스','water':'수도'}
UNITS={'electric':'kWh','gas':'원본 단위 미확정','water':'m³'}
def ratio(a,b):
 return a/b if a is not None and b is not None and b>0 else None
def delta(a,b):
 r=ratio(a,b);return (r-1)*100 if r is not None else None
def median(a):return st.median(a) if a else None
def util(r,k,f):
 return r['utility'].get(k,{}).get(f) if r else None
def decomposition(a,q,b,p):
 """Exact symmetric decomposition of amount delta into volume and effective unit cost."""
 if any(v is None for v in [a,q,b,p]) or q<=0 or p<=0:return None
 ra=a/q;rb=b/p
 volume=(q-p)*(ra+rb)/2;rate=(ra-rb)*(q+p)/2
 return {'difference':a-b,'volume':volume,'effective_rate':rate,'rate_now':ra,'rate_before':rb}
def screen(q,history):
 if q is None or len(history)<3:return None
 med=median(history)
 if med is None or med<=0:return None
 pct=delta(q,med);mad=median([abs(x-med) for x in history])
 # 20% screening AND robust spread; 40% high only if screen satisfied.
 # A minimum 10% scale prevents near-zero MAD from exaggerating a stable series.
 scale=max(1.4826*mad,med*.10)
 z=(q-med)/scale
 if abs(pct)<20 or abs(z)<2:return None
 return {'level':'high' if abs(pct)>=40 and abs(z)>=3 else 'watch','direction':'increase' if pct>0 else 'decrease','percent':pct,'robust_score':z}
def build_ops(approved,weather_monthly):
 rows={(r['year'],r['month']):r for r in approved}
 weather={(r['year'],r['month']):r for r in weather_monthly}
 result=[];alerts=[]
 for (y,m),r in sorted(rows.items()):
  prior=rows.get((y-1,m));w=weather.get((y,m));wprev=weather.get((y-1,m))
  for k in KINDS:
   q=util(r,k,'quantity');a=util(r,k,'amount')
   if a is None:continue
   pq=util(prior,k,'quantity');pa=util(prior,k,'amount')
   hist=[util(rows.get((yy,m)),k,'quantity') for yy in range(y-3,y)]
   hist=[v for v in hist if v is not None]
   med=median(hist);f=screen(q,hist);cost=decomposition(a,q,pa,pq)
   # Water bimonthly bill period not comparable to single calendar-month visits/days.
   entry={'year':y,'month':m,'kind':k,'revision_id':r['id'],'amount':a,'quantity':q,'prior_amount':pa,'prior_quantity':pq,
    'amount_yoy':delta(a,pa),'quantity_yoy':delta(q,pq),'median_quantity':med,'history_n':len(hist),
    'cost':cost,'visits':r.get('visits'),'actual_days':r.get('actual_days'),'scheduled_days':r.get('scheduled_days'),
    'quantity_per_visit':ratio(q,r.get('visits')) if k!='water' else None,
    'quantity_per_actual_day':ratio(q,r.get('actual_days')) if k!='water' else None,
    'quantity_per_scheduled_day':ratio(q,r.get('scheduled_days')) if k!='water' else None,
    'hdd':w.get('hdd') if w else None,'cdd':w.get('cdd') if w else None,
    'hdd_yoy':delta(w.get('hdd'),wprev.get('hdd')) if w and wprev else None,
    'cdd_yoy':delta(w.get('cdd'),wprev.get('cdd')) if w and wprev else None,
    'visits_yoy':delta(r.get('visits'),prior.get('visits')) if prior else None,
    'flag':f}
   if f:
    # stable version-specific key so altered approved data never masquerades as reviewed old result
    baseline_ids=",".join(str(rows[(yy,m)]['id']) for yy in range(y-3,y) if (yy,m) in rows and util(rows[(yy,m)],k,'quantity') is not None)
    alert_id=f"{r['id']}:{k}:quantity-v1:{baseline_ids}"
    entry['alert_id']=alert_id
    checks=['검침 시작·종료일, 단위 및 고지서 원본 확인']
    if k=='water':checks+=['격월 검침기간 및 누수·수전 사용량 점검']
    else:
     checks+=['기온·운영시간·휴관일 변화 확인','GHP/EHP 운전기록 및 시설별 이용현황 검토']
     if k=='gas':checks+=['도시가스 원본 사용량 단위·환산 기준 확인']
    if f['direction']=='decrease':checks+=['휴관·설비 미가동·계량 누락 여부 확인']
    alerts.append({'id':alert_id,'year':y,'month':m,'kind':k,'revision_id':r['id'],'level':f['level'],'direction':f['direction'],'percent':f['percent'],'quantity':q,'baseline':med,'history_n':len(hist),'checks':checks})
   result.append(entry)
 return {'records':result,'alerts':alerts,'screening':{'years':3,'min_history':3,'watch_pct':20,'watch_score':2,'high_pct':40,'high_score':3,'scale_floor_pct':10}}
def expected_months(kind):return list(range(1,13)) if kind!='water' else [1,3,5,7,9,11]
def goal_progress(approved,goal):
 y=int(goal['year']);b=int(goal['baseline_year']);k=goal['kind'];metric=goal['metric'];cut=goal['reduction_pct']/100
 records={(r['year'],r['month']):r for r in approved}
 months=expected_months(k)
 saved=json.loads(goal['baseline_snapshot']) if goal.get('baseline_snapshot') else None
 base={m:saved['values'].get(str(m)) if saved else util(records.get((b,m)),k,metric) for m in months}
 actual={m:util(records.get((y,m)),k,metric) for m in months}
 valid=[m for m in months if base[m] is not None and actual[m] is not None]
 base_complete=all(base[m] is not None for m in months)
 # Unexpected billing months prevent an apparently complete like-for-like target result.
 unexpected=[m for m in range(1,13) if m not in months and util(records.get((y,m)),k,metric) is not None]
 unexpected_base=saved['unexpected'] if saved else [m for m in range(1,13) if m not in months and util(records.get((b,m)),k,metric) is not None]
 annual_base=sum(base.values()) if base_complete and not unexpected_base else None
 paired_base=sum(base[m] for m in valid) if valid else None
 paired_actual=sum(actual[m] for m in valid) if valid else None
 reduction=(1-paired_actual/paired_base)*100 if paired_base and paired_base>0 else None
 return {'expected_months':months,'matched_months':valid,'unexpected_months':unexpected,'baseline_unexpected_months':unexpected_base,
 'baseline_values':base,'annual_base':annual_base,'annual_target':annual_base*(1-cut) if annual_base is not None else None,
 'matched_base':paired_base,'matched_actual':paired_actual,'matched_target':paired_base*(1-cut) if paired_base is not None else None,
 'reduction_pct':reduction,'target_achievement_pct':reduction/goal['reduction_pct']*100 if reduction is not None and goal['reduction_pct']>0 else None,
 'complete':len(valid)==len(months) and base_complete and not unexpected and not unexpected_base}
