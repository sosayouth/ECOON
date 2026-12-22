"""V0.22 cost change / coverage / scenario methods. No network or database."""
from math import isfinite
from statistics import correlation, median
from calendar import monthrange
KINDS=('electric','gas','water')
def known(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x) and x>=0
def rate(u):
 a,q=u.get('amount'),u.get('quantity')
 return a/q if known(a) and known(q) and q>0 else None
def decomposition(old,new):
 """Symmetric price/quantity decomposition. No imputation; residual not classified."""
 a,b=old.get('amount'),new.get('amount');q0,q1=old.get('quantity'),new.get('quantity')
 if not known(a) or not known(b):return None
 d=b-a;p0,p1=rate(old),rate(new)
 if p0 is None or p1 is None:return dict(total=d,quantity=None,rate=None,unclassified=d)
 q=(q1-q0)*(p0+p1)/2;p=(p1-p0)*(q0+q1)/2
 return dict(total=d,quantity=q,rate=p,unclassified=d-q-p)
def annual(rows,year,kind):
 items={(r['year'],r['month']):r for r in rows}
 if len(items)!=len(rows):raise ValueError('duplicate periods')
 out=[];missing=0
 for m in range(1,13):
  a=items.get((year-1,m),{}).get(kind,{});b=items.get((year,m),{}).get(kind,{})
  d=decomposition(a,b)
  if d is None:missing+=1
  else:out.append({'month':m,**d})
 valid=[r for r in out if r['quantity'] is not None]
 return {'matched':len(out),'classified':len(valid),'missing':missing,'total':sum(r['total'] for r in out) if out else None,'quantity':sum(r['quantity'] for r in valid) if valid else None,'rate':sum(r['rate'] for r in valid) if valid else None,'unclassified':sum(r['unclassified'] for r in out) if out else None,'months':out}
def relationships(rows,kind,weather):
 out={}
 for f in ('hdd','cdd','visits','actual_days'):
  pairs=[]
  for r in rows:
   q=r.get(kind,{}).get('quantity');x=weather.get((r['year'],r['month']),{}).get(f) if f in ('hdd','cdd') else r.get(f)
   if known(q) and known(x):pairs.append([x,q])
  try:c=correlation(*zip(*pairs)) if len(pairs)>=3 else None
  except (ValueError,ArithmeticError):c=None
  out[f]={'n':len(pairs),'r':c,'points':pairs}
 return out
def baseline(rows,year,kind):
 """Recent three same-month medians; fallback bills are not split into price/quantity."""
 output=[]
 for m in range(1,13):
  hist=[r[kind] for r in rows if year-3<=r['year']<year and r['month']==m and kind in r]
  paired=[(u['quantity'],rate(u)) for u in hist if rate(u) is not None]
  amounts=[u['amount'] for u in hist if known(u.get('amount'))]
  if paired:
   q=median(x[0] for x in paired);p=median(x[1] for x in paired);a=q*p;method='quantity_rate'
  else:q=p=None;a=median(amounts) if amounts else None;method='bill_only' if amounts else 'missing'
  output.append({'month':m,'amount':a,'quantity':q,'rate':p,'method':method,'n':len(paired) if paired else len(amounts)})
 return output
def solar_summary(logs):
 seen=set();total=0;self_used=0;savings=0;n=0;sn=0;cn=0
 for r in logs:
  day=r['date']
  if day in seen:raise ValueError('duplicate solar date')
  seen.add(day);g,s,p=(r.get(k) for k in ('generation','self_consumed','avoided_rate'))
  if not known(g) or (s is not None and (not known(s) or s>g)) or (p is not None and not known(p)):raise ValueError('invalid solar')
  total+=g;n+=1
  if s is not None:
   self_used+=s;sn+=1
   if p is not None:savings+=s*p;cn+=1
 return {'generation':total if n else None,'self_consumed':self_used if sn else None,'avoided_cost':savings if cn else None,'days':n,'self_days':sn,'cost_days':cn}
def demo_fixture():
 """All numbers and dates below are generated; no institutional source reads."""
 rows=[];weather={}
 for y in (2025,2026):
  for m in range(1,13):
   cold=max(0,6-abs(m-1 if m<=6 else m-13))*65
   hot=max(0,4-abs(m-8))*48
   days=20+m%4;visits=2000+135*m+200*(y-2025)
   r=dict(year=y,month=m,visits=visits,actual_days=days)
   for k,q,p in [('electric',3200+hot*10+visits*.25,155+12*(y-2025)),('gas',400+cold*3,1100+80*(y-2025)),('water',100+visits*.045,1350+40*(y-2025))]:
    q=round(q*(1+.045*(y-2025)));r[k]={'amount':round(q*p),'quantity':q,'effective_rate':p,'official_tariff':None}
   rows.append(r);weather[(y,m)]={'hdd':cold,'cdd':hot}
 return rows,weather
def demo_payload():
 rows,weather=demo_fixture()
 return {'synthetic':True,'analysis':{k:{'change':annual(rows,2026,k),'relations':relationships(rows,k,weather),'forecast':baseline(rows,2027,k)} for k in KINDS},'solar':solar_summary([{'date':f'2026-06-{d:02}','generation':100+d*3,'self_consumed':80+d,'avoided_rate':160} for d in range(1,8)])}
