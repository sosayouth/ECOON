from pathlib import Path
import sqlite3,json,hashlib,calendar,math
from contextlib import contextmanager
@contextmanager
def atomic(c):
 c.execute("SAVEPOINT ecoon_atomic")
 try:
  yield
 except BaseException:
  c.execute("ROLLBACK TO ecoon_atomic");c.execute("RELEASE ecoon_atomic");raise
 else:c.execute("RELEASE ecoon_atomic")
ROOT=Path(__file__).parent
def open_db(path=':memory:'):
 c=sqlite3.connect(path);c.row_factory=sqlite3.Row;c.executescript((ROOT/'schema.sql').read_text());return c
def ensure_num(v,integer=False):
 if v is None:return
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 or (integer and int(v)!=v):raise ValueError('invalid numeric field')
def new_revision(c,facility,record,actor,role,batch=None):
 if role not in ('editor','admin','importer'):raise PermissionError('write denied')
 if role=='importer' and (not batch or actor!='legacy-import'):raise PermissionError('historical import only')
 y,m=record['year'],record['month']
 if type(y)!=int or type(m)!=int or not 2017<=y<=2100 or not 1<=m<=12:raise ValueError('invalid period')
 for k in ('visits','youth','scheduled_days','actual_days','covid_open_days'):
  ensure_num(record.get(k),True)
  if k.endswith('days') and record.get(k) is not None and record[k]>calendar.monthrange(y,m)[1]:raise ValueError('days out of range')
 for key in ('electric','gas','water'):
  item=record[key]
  for k in ('amount','quantity','effective_rate','official_tariff'):ensure_num(item.get(k),k=='amount')
  if item.get('amount') is None and (item.get('quantity') is not None or item.get('effective_rate') is not None):raise ValueError('no bill amount; keep observation separately')
 with atomic(c):
  old=c.execute('SELECT id,revision FROM monthly_revision WHERE facility_id=? AND year=? AND month=? ORDER BY revision DESC LIMIT 1',(facility,y,m)).fetchone()
  rid=c.execute('INSERT INTO monthly_revision(facility_id,year,month,revision,parent_id,batch_id,created_by) VALUES(?,?,?,?,?,?,?)',(facility,y,m,old['revision']+1 if old else 1,old['id'] if old else None,batch,actor)).lastrowid
  for key,unit in [('electric','kWh'),('gas','원본 단위 미확정'),('water','m³')]:
   item=record[key];c.execute('INSERT INTO utility_item VALUES(?,?,?,?,?,?,?,?)',(rid,key,item.get('amount'),item.get('quantity'),unit,item.get('effective_rate'),item.get('official_tariff'),'recorded' if item.get('amount') is not None else 'not_recorded'))
  c.execute('INSERT INTO operations_item VALUES(?,?,?,?,?,?)',(rid,*[record.get(k) for k in ('visits','youth','scheduled_days','actual_days','covid_open_days')]))
  c.execute('INSERT INTO status_event(revision_id,state,actor,reason) VALUES(?,?,?,?)',(rid,'draft',actor,None))
 return rid
def transition(c,rid,state,actor,role,reason=None):
 r=c.execute('SELECT * FROM revision_status WHERE id=?',(rid,)).fetchone()
 if not r:raise ValueError('unknown revision')
 if role=='importer' and (not r['batch_id'] or actor!='legacy-import' or r['created_by']!=actor):raise PermissionError('historical import only')
 if role=='editor' and r['created_by']!=actor:raise PermissionError('not owner')
 allowed={('draft','submitted'):{'editor','admin','importer'},('submitted','approved'):{'reviewer','admin','importer'},('submitted','rejected'):{'reviewer','admin'}}
 if role not in allowed.get((r['state'],state),set()):raise PermissionError('invalid transition')
 if state=='approved' and role!='importer' and r['created_by']==actor:raise PermissionError('self approval denied')
 if state=='rejected' and not reason:raise ValueError('reason required')
 with atomic(c):c.execute('INSERT INTO status_event(revision_id,state,actor,reason) VALUES(?,?,?,?)',(rid,state,actor,reason))
def seed(c,source):
 with atomic(c):return _seed(c,source)
def _seed(c,source):
 raw=Path(source).read_bytes();d=json.loads(raw);sha=hashlib.sha256(raw).hexdigest();batch='legacy-'+sha[:16]
 if c.execute('SELECT 1 FROM source_batch WHERE sha256=?',(sha,)).fetchone():return False
 with atomic(c):
  c.execute('INSERT OR IGNORE INTO facility VALUES(?,?)',('sosa','소사청소년센터'))
  c.execute('INSERT INTO source_batch(id,description,sha256) VALUES(?,?,?)',(batch,'V0.2 표준화 자료 / 원본 검토 필요',sha))
 # Historical import pre-approved only in isolated test DB; production needs review.
 for r in d['monthly']:
  rid=new_revision(c,'sosa',r,'legacy-import','importer',batch)
  transition(c,rid,'submitted','legacy-import','importer');transition(c,rid,'approved','legacy-import','importer','검증용 역사자료')
 with atomic(c):
  for eq in d['equipment']:
   eid='GHP-'+str(eq['id']);c.execute('INSERT INTO equipment VALUES(?,?,?,?,?,?,?,?,?)',(eid,'sosa',eq['model'],eq['floor'],eq['spaces'],eq['connections'],eq['hours'],eq['oil'],batch))
   for h in eq['history']:c.execute('INSERT OR IGNORE INTO repair(equipment_id,date_raw,description,batch_id) VALUES(?,?,?,?)',(eid,h['date'],h['description'],batch))
  c.execute('INSERT INTO forecast_run VALUES(?,?,?,?,?,?)',('v02-baseline','sosa',batch,'2026-10 bills / 2026-09 visits',json.dumps(d['best_models']),1))
  for r in d['forecast2027']:c.execute('INSERT INTO forecast_month VALUES(?,?,?,?,?,?)',('v02-baseline',2027,r['month'],r['electric'],r['gas'],r['water']))
 return True
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('output');a=p.parse_args()
 c=open_db(a.output);seed(c,ROOT.parent/'data.json')
 print('monthly revisions',c.execute('SELECT count(*) FROM monthly_revision').fetchone()[0]);print('utility records',c.execute("SELECT count(*) FROM utility_item WHERE billing_status='recorded'").fetchone()[0]);print('repairs',c.execute('SELECT count(*) FROM repair').fetchone()[0])
