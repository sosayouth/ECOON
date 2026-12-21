"""Time-ordered forecast comparison; ERA5-Land reanalysis not AWS station readings."""
from pathlib import Path
from collections import defaultdict
import json,calendar,datetime,statistics as st,math,hashlib
import numpy as np
ROOT=Path(__file__).parent
K=('electric','gas','water')
METHODS=['direct_previous','direct_mean3','direct_median3','direct_mean5','quantity_rate','weather_quantity_rate']
NAMES={'direct_previous':'전년도 동월 (결측 시 5년 평균)','direct_mean3':'최근 3년 동월 평균','direct_median3':'최근 3년 동월 중앙값','direct_mean5':'최근 5년 동월 평균','quantity_rate':'사용량·실효단가 분리','weather_quantity_rate':'기상·사용량·실효단가 모델'}
def mean(xs):return st.mean(xs) if xs else None
def corr(x,y):
 try:return st.correlation(x,y) if len(x)>=3 else None
 except st.StatisticsError:return None
def weather_daily(path=ROOT/'weather_reanalysis.json'):
 d=json.loads(path.read_text());j=d['response'];v=j['daily'];u=j['daily_units']
 if d['dataset_type']!='reanalysis' or any(u[x]!='°C' for x in ['temperature_2m_mean','temperature_2m_min','temperature_2m_max']):raise ValueError('weather metadata mismatch')
 dates=v['time'];fields=['temperature_2m_mean','temperature_2m_max','temperature_2m_min']
 if len(set(dates))!=len(dates) or any(len(v[k])!=len(dates) for k in fields):raise ValueError('weather duplicate or length mismatch')
 out=[]
 for i,day in enumerate(dates):
  datetime.date.fromisoformat(day);t,hi,lo=[v[k][i] for k in fields]
  if any(x is not None and (not math.isfinite(x) or not -60<=x<=60) for x in (t,hi,lo)):raise ValueError('invalid temperature')
  if all(x is not None for x in (t,hi,lo)) and not lo<=t<=hi:raise ValueError('inconsistent temperature')
  out.append(dict(date=day,mean=t,max=hi,min=lo))
 return d,out
def monthly_weather(days):
 g=defaultdict(list)
 for r in days:g[(int(r['date'][:4]),int(r['date'][5:7]))].append(r)
 out={}
 for (y,m),items in sorted(g.items()):
  vals=[r['mean'] for r in items if r['mean'] is not None];expected=calendar.monthrange(y,m)[1]
  full=len(vals)==expected and len({r['date'] for r in items})==expected
  out[(y,m)]={'year':y,'month':m,'valid_days':len(vals),'expected_days':expected,'mean_temp':mean(vals),'hdd':sum(max(0,18-t) for t in vals) if full else None,'cdd':sum(max(0,t-24) for t in vals) if full else None}
 return out
def val(r,k,f):return r[k].get(f)
def valid_hist(rows,k,f,y,m,years):
 return [val(r,k,f) for r in rows if y-years<=r['year']<y and r['month']==m and val(r,k,f) is not None]
def climatology(weather,y,m):
 a=[w for (yy,mm),w in weather.items() if y-5<=yy<y and mm==m and w['hdd'] is not None]
 if len(a)<2:return None
 return (mean([w['hdd'] for w in a]),mean([w['cdd'] for w in a]))
def close_fraction(r):
 op=r.get('covid_open_days');sc=r.get('scheduled_days')
 return max(0,min(1,1-op/sc)) if op is not None and sc else 0.0
def features(m,hdd,cdd,closure):
 return [hdd,cdd,math.sin(2*math.pi*m/12),math.cos(2*math.pi*m/12),closure]
def ridge_predict(X,Y,x):
 X=np.array(X,float);Y=np.array(Y,float);mu=X.mean(axis=0);sd=X.std(axis=0);sd[sd<1e-9]=1
 Z=(X-mu)/sd;coef=np.linalg.solve(Z.T@Z+np.eye(Z.shape[1]),Z.T@(Y-Y.mean()))
 return float(max(0,Y.mean()+((np.array(x)-mu)/sd)@coef))
def weather_qty(rows,weather,k,y,m):
 clima=climatology(weather,y,m)
 if clima is None:return None
 X=[];Y=[]
 for r in rows:
  if r['year']>=y:continue
  q=val(r,k,'quantity');w=weather.get((r['year'],r['month']))
  if q is None or not w or w['hdd'] is None:continue
  X.append(features(r['month'],w['hdd'],w['cdd'],close_fraction(r)));Y.append(q)
 if len(Y)<36:return None
 return ridge_predict(X,Y,features(m,*clima,0))
def predict(rows,weather,k,y,m,method):
 # Every value used comes from years strictly before target year, including weather normals.
 if method.startswith('direct'):
  n={'direct_previous':1,'direct_mean3':3,'direct_median3':3,'direct_mean5':5}[method]
  arr=valid_hist(rows,k,'amount',y,m,n)
  if not arr:arr=valid_hist(rows,k,'amount',y,m,5)
  if not arr:return None
  return (st.median(arr) if method=='direct_median3' else st.mean(arr),None,None)
 rate=valid_hist(rows,k,'effective_rate',y,m,2)
 if not rate:rate=valid_hist(rows,k,'effective_rate',y,m,5)
 if not rate:return None
 r=st.median(rate)
 if method=='weather_quantity_rate':q=weather_qty(rows,weather,k,y,m)
 else:
  a=valid_hist(rows,k,'quantity',y,m,3)
  if not a:a=valid_hist(rows,k,'quantity',y,m,5)
  q=mean(a)
 if q is None:return None
 return (q*r,q,r)
def metrics(a):
 if not a:return {'n':0,'wape':None,'mae':None}
 den=sum(v for v,p in a)
 return {'n':len(a),'wape':sum(abs(v-p) for v,p in a)/den*100 if den else None,'mae':mean([abs(v-p) for v,p in a])}
def evaluate(rows,weather,k,methods,years):
 # compare only common eligible months, for the exact same outcome rows
 pairs={m:[] for m in methods}
 for r in rows:
  y,m=r['year'],r['month'];actual=val(r,k,'amount')
  if y not in years or actual is None:continue
  predictions=[predict(rows,weather,k,y,m,method) for method in methods]
  if any(p is None for p in predictions):continue
  for method,p in zip(methods,predictions):pairs[method].append((actual,p[0]))
 return {m:metrics(pairs[m]) for m in methods}
def residuals(x,controls):
 a=np.asarray(x,float);z=np.column_stack([np.ones(len(a)),np.array(controls,float)])
 return (a-z@np.linalg.lstsq(z,a,rcond=None)[0]).tolist()
def relationships(rows,weather,k):
 a=[]
 for r in rows:
  w=weather.get((r['year'],r['month']))
  if w and w['hdd'] is not None and val(r,k,'quantity') is not None:a.append((r,w))
 qty=[r[k]['quantity'] for r,w in a];h=[w['hdd'] for r,w in a];c=[w['cdd'] for r,w in a]
 # raw temperature relation with full overlap; weather and visits adjusted relationships use common overlap
 b=[(r,w) for r,w in a if r['visits'] is not None]
 x=[r['visits'] for r,w in b];q=[r[k]['quantity'] for r,w in b]
 control=[[w['hdd'],w['cdd'],math.sin(2*math.pi*r['month']/12),math.cos(2*math.pi*r['month']/12)] for r,w in b]
 return {'weather_n':len(a),'hdd_corr':corr(qty,h),'cdd_corr':corr(qty,c),'visits_n':len(b),'visits_raw':corr(x,q),'visits_adjusted':corr(residuals(x,control),residuals(q,control)) if len(b)>8 else None,
 'scatter':[dict(year=r['year'],month=r['month'],quantity=r[k]['quantity'],hdd=round(w['hdd'],2),cdd=round(w['cdd'],2),visits=r['visits']) for r,w in a]}
def generate(rows,weather):
 scores={};chosen={};forecast=[]
 for k in K:
  methods=METHODS if k!='water' else METHODS[:-1]
  tune=evaluate(rows,weather,k,methods,{2023,2024,2025});hold=evaluate(rows,weather,k,methods,{2026})
  best=min(methods,key=lambda m:tune[m]['wape'] if tune[m]['wape'] is not None else float('inf'))
  scores[k]={'tune':tune,'holdout':hold,'selected':best};chosen[k]=best
 for m in range(1,13):
  line={'year':2027,'month':m,'weather':climatology(weather,2027,m)}
  for k in K:
   if k=='water' and not valid_hist(rows,'water','amount',2027,m,5):p=None
   else:p=predict(rows,weather,k,2027,m,chosen[k])
   line[k]=round(p[0]) if p else None
   line[k+'_quantity']=round(p[1],3) if p and p[1] is not None else None
   line[k+'_rate']=round(p[2],3) if p and p[2] is not None else None
  forecast.append(line)
 return {'scores':scores,'forecast':forecast,'relationships':{k:relationships(rows,weather,k) for k in K[:2]},'methods':NAMES}
def main():
 d,days=weather_daily();w=monthly_weather(days)
 rows=json.loads((ROOT/'data.json').read_text())['monthly']
 result=generate(rows,w)
 result.update({'weather_monthly':list(w.values()),'weather_meta':{k:d[k] for k in ('provider','dataset_type','request_url','downloaded_utc','sha256')},'grid':{k:d['response'][k] for k in ('latitude','longitude','elevation')},'weather_days':len(days),'source_hash':hashlib.sha256((ROOT/'data.json').read_bytes()).hexdigest(),'weather_base':{'heating':18,'cooling':24}})
 (ROOT/'analytics_v05.json').write_text(json.dumps(result,ensure_ascii=False,allow_nan=False))
 for k in K:print(k,result['scores'][k]['selected'],result['scores'][k]['tune'][result['scores'][k]['selected']],result['scores'][k]['holdout'][result['scores'][k]['selected']],sum(r[k] or 0 for r in result['forecast']))
 print('corr:',{k:{key:round(v,3) if isinstance(v,float) else v for key,v in r.items() if key!='scatter'} for k,r in result['relationships'].items()})
 print('days',len(days),'months',len(w),'full',sum(x['hdd'] is not None for x in w.values()))
if __name__=='__main__':main()
