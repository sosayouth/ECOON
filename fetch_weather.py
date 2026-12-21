"""Fetch public ERA5-Land reanalysis at the approximate Bucheon AWS location—not station observations."""
import urllib.parse,urllib.request,json,hashlib,datetime,time,argparse
from pathlib import Path
ROOT=Path(__file__).parent
def fetch(start,end,output):
 params={'latitude':37.5,'longitude':126.7667,'start_date':start,'end_date':end,'daily':'temperature_2m_mean,temperature_2m_max,temperature_2m_min','timezone':'Asia/Seoul','models':'era5_land','cell_selection':'land'}
 url='https://archive-api.open-meteo.com/v1/archive?'+urllib.parse.urlencode(params)
 with urllib.request.urlopen(url,timeout=45) as response:raw=response.read(4_000_000)
 j=json.loads(raw)
 if j.get('error'):raise ValueError(j.get('reason'))
 days=j['daily']['time'];a=datetime.date.fromisoformat(start);b=datetime.date.fromisoformat(end)
 if days!=[(a+datetime.timedelta(days=i)).isoformat() for i in range((b-a).days+1)]:raise ValueError('Date coverage mismatch')
 record={'provider':'Open-Meteo / Copernicus ERA5-Land','dataset_type':'reanalysis','request_url':url,'downloaded_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sha256':hashlib.sha256(raw).hexdigest(),'response':j}
 Path(output).write_text(json.dumps(record,ensure_ascii=False,allow_nan=False))
 print(len(days),days[0],days[-1],j['latitude'],j['longitude'],'valid mean',sum(v is not None for v in j['daily']['temperature_2m_mean']))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--start',default='2017-01-01');p.add_argument('--end',default='2026-11-30');p.add_argument('--output',default=str(ROOT/'weather_reanalysis.json'));a=p.parse_args();fetch(a.start,a.end,a.output)
