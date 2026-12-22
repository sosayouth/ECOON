import base64,io,json,threading,unittest,urllib.request,urllib.error
from openpyxl import load_workbook
from monthly_v21 import FIELDS,template,read_input,preview,check_rows
from monthly_v21_local import create_server

def fixture(rows):
 w=load_workbook(io.BytesIO(template()));s=w['월별입력']
 for row in rows:s.append([row.get(k) for k in FIELDS])
 b=io.BytesIO();w.save(b);w.close();return b.getvalue()
GOOD={'year':2027,'month':1,'electric_amount':120000,'electric_quantity':500,'electric_tariff':150,'gas_amount':0,'visits':300,'youth':200,'actual_days':25}
def fixture_payload():return preview(read_input('fixture.xlsx',fixture([GOOD,{**GOOD,'month':2,'water_amount':20000,'water_quantity':25}])))
class Tests(unittest.TestCase):
 def test_workbook(self):
  x=fixture_payload();self.assertEqual(x['count'],2);self.assertEqual(x['complete_months'],1);self.assertEqual(x['known_amount'],260000);self.assertIsNone(x['batch'][0]['payload']['utility']['water']['amount']);self.assertEqual(x['batch'][0]['payload']['utility']['gas']['amount'],0);self.assertEqual(x['batch'][0]['payload']['utility']['electric']['tariff'],150);self.assertEqual(len(x['sha256']),64)
  self.assertEqual(x['batch'][0],preview(check_rows([(2,GOOD)]))['batch'][0])
 def test_bad(self):
  for row in [{**GOOD,'month':2,'actual_days':29},{**GOOD,'youth':301},{**GOOD,'electric_amount':'=1+2'},{**GOOD,'electric_amount':-1},{**GOOD,'year':2026},{**GOOD,'water_quantity':2},{**GOOD,'electric_amount':True}]:
   with self.subTest(row=row),self.assertRaises(ValueError):read_input('fixture.xlsx',fixture([row]))
  with self.assertRaises(ValueError):read_input('fixture.xlsx',fixture([GOOD,GOOD]))
  with self.assertRaises(ValueError):read_input('fixture.xlsx',b'badzip')
 def test_http(self):
  srv=create_server();th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();url=f'http://127.0.0.1:{srv.server_port}'
  try:
   token=json.load(urllib.request.urlopen(url+'/token'))['token']
   body=json.dumps({'name':'fixture.xlsx','data':base64.b64encode(fixture([GOOD])).decode()}).encode()
   def req(origin,auth):return urllib.request.Request(url+'/preview',data=body,headers={'Content-Type':'application/json','Origin':origin,'X-Ecoon-Token':auth})
   for origin,auth in [('https://example.invalid',token),(url,'fake')]:
    with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(req(origin,auth))
    self.assertEqual(e.exception.code,403)
   data=json.load(urllib.request.urlopen(req(url,token)));self.assertEqual(data['count'],1);self.assertEqual(data['known_amount'],120000)
  finally:srv.shutdown();srv.server_close();th.join()
if __name__=='__main__':unittest.main()
