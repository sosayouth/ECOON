"""Synthetic CI smoke test; no institution data files needed."""
import unittest,tempfile,subprocess,re,sys,json,urllib.request,urllib.error,os
from pathlib import Path
from auth_local import create_account
from local_db import open_db
ROOT=Path(__file__).parent
class CodeOnlyTest(unittest.TestCase):
 def test_synthetic_authenticated_read(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)
   record={'year':2025,'month':1,'electric':{'amount':100,'quantity':2,'effective_rate':50},'gas':{},'water':{},'visits':10}
   (p/'data.json').write_text(json.dumps({'monthly':[record],'equipment':[],'best_models':{},'forecast2027':[]}))
   (p/'analytics_v05.json').write_text(json.dumps({'weather_monthly':[]}))
   (p/'weather_reanalysis.json').write_text(json.dumps({'provider':'synthetic fixture','dataset_type':'reanalysis','sha256':'0'*64,'response':{'daily_units':{k:'°C' for k in ('temperature_2m_mean','temperature_2m_min','temperature_2m_max')},'daily':{'time':['2025-01-01'],'temperature_2m_mean':[0],'temperature_2m_min':[-1],'temperature_2m_max':[1]}}}))
   c=open_db(p/'db.sqlite');create_account(c,'synthetic-viewer','synthetic test password','Synthetic','viewer');c.close()
   proc=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--db',str(p/'db.sqlite'),'--port','0','--no-periodic-backup'],env={**os.environ,'ECOON_DATA_DIR':str(p)},stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   try:
    line=proc.stdout.readline();self.assertIn('http://127.0.0.1:',line);url=re.search(r'http://127\.0\.0\.1:\d+',line).group()
    with self.assertRaises(urllib.error.HTTPError) as ex:urllib.request.urlopen(url+'/api/state')
    self.assertEqual(ex.exception.code,401)
    login=urllib.request.urlopen(url).read().decode();token=json.loads(re.search(r'const TOKEN=(.*?);',login).group(1))
    req=urllib.request.Request(url+'/api/login',data=json.dumps({'username':'synthetic-viewer','password':'synthetic test password'}).encode(),headers={'Content-Type':'application/json','X-Ecoon-Token':token})
    with urllib.request.urlopen(req) as res:cookie=res.headers['Set-Cookie'].split(';')[0]
    state=json.load(urllib.request.urlopen(urllib.request.Request(url+'/api/state',headers={'Cookie':cookie})))
    self.assertEqual(state['approved'][0]['utility']['electric']['amount'],100)
   finally:proc.terminate();proc.wait();proc.stdout.close();proc.stderr.close()
if __name__=='__main__':unittest.main(verbosity=2)
