"""Import KMA daily CSV into monthly weather features; reject duplicate dates and mixed stations.
Input: KMA AWS daily CSV (UTF-8 or CP949). No API credentials in this script.
Usage: python weather_import.py KMA.csv --station 433 --output weather_monthly.csv
"""
import argparse, calendar, csv
from pathlib import Path
import pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--station',type=int,default=433);p.add_argument('--output',default='weather_monthly.csv');p.add_argument('--heat-base',type=float,default=18);p.add_argument('--cool-base',type=float,default=24);args=p.parse_args()
 for encoding in ['utf-8-sig','cp949']:
  try:d=pd.read_csv(args.input,encoding=encoding);break
  except UnicodeDecodeError:continue
 else:raise ValueError('CSV encoding unsupported')
 d.columns=d.columns.str.strip()
 def col(prefixes,required=True):
  for c in d.columns:
   if any(c.startswith(v) for v in prefixes):return c
  if required:raise ValueError(f'Missing column: {prefixes}')
  return None
 date=col(['일시','날짜','date']); station=col(['지점번호','지점','station'])
 d=d[pd.to_numeric(d[station],errors='coerce')==args.station].copy()
 if not len(d):raise ValueError('No rows matched station')
 d['date']=pd.to_datetime(d[date],errors='raise').dt.normalize()
 if d['date'].duplicated().any():raise ValueError('Duplicate date: resolve original observations first')
 a=col(['평균기온','mean_temp']);b=col(['최고기온','max_temp'],False);c=col(['최저기온','min_temp'],False)
 for field,source in [('mean',a),('max',b),('min',c)]:
  d[field]=pd.to_numeric(d[source],errors='coerce') if source else float('nan')
  d.loc[~d[field].between(-50,55),field]=float('nan')
 d['hdd']=(args.heat_base-d['mean']).clip(lower=0);d['cdd']=(d['mean']-args.cool_base).clip(lower=0)
 out=[]
 for period,g in d.groupby(d.date.dt.to_period('M')):
  count=int(g['mean'].count());days=calendar.monthrange(period.year,period.month)[1]
  out.append({'year':period.year,'month':period.month,'station':args.station,'valid_days':count,'expected_days':days,'coverage':round(count/days,4),'mean_temp':round(g['mean'].mean(),3) if count else None,'hdd':round(g['hdd'].sum(),3) if count==days else None,'cdd':round(g['cdd'].sum(),3) if count==days else None,'heat_base':args.heat_base,'cool_base':args.cool_base,'source':'KMA AWS daily CSV'})
 pd.DataFrame(out).to_csv(args.output,index=False,encoding='utf-8-sig');print(f'{len(out)} monthly records; incomplete months have blank degree-day totals')
if __name__=='__main__':main()
