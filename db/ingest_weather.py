"""Store the verified reanalysis snapshot under a distinct non-AWS station key."""
import json,sqlite3,hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from analysis_v05 import weather_daily
from local_db import atomic
STATION='ERA5LAND_BUCHEON_GRID_37.5_126.80002'
def seed_weather(c,source=ROOT/'weather_reanalysis.json'):
 d,days=weather_daily(source)
 src=d['provider']+' / response SHA256 '+d['sha256']
 with atomic(c):
  for v in days:
   values=(STATION,v['date'],v['mean'],v['max'],v['min'],None,src,'reanalysis_not_station_observation')
   prior=c.execute('SELECT * FROM weather_daily WHERE station=? AND observed_date=?',values[:2]).fetchone()
   if prior is not None:
    if tuple(prior)!=values:raise ValueError('기존 기상자료와 다른 값: '+v['date'])
   else:c.execute('INSERT INTO weather_daily VALUES(?,?,?,?,?,?,?,?)',values)
 return len(days)
