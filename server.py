"""ECO:ON local-only evaluation server. No facility controls, remote auth or cloud writes."""
from pathlib import Path
import sys,os,json,sqlite3,base64,csv,io,math,secrets,datetime,zipfile
from http.server import HTTPServer,BaseHTTPRequestHandler
sys.path.insert(0,str(Path(__file__).parent/'db'))
from local_db import open_db,seed,new_revision,transition,atomic,ensure_num
from ingest_weather import seed_weather
from operations_v06 import build_ops,goal_progress
from auth_local import Sessions,verify
from backup_local import start_periodic
from http.cookies import SimpleCookie, CookieError
ROOT=Path(__file__).parent
DATA_ROOT=Path(os.environ.get('ECOON_DATA_DIR',ROOT)).resolve()
KINDS=('electric','gas','water')
FIELDS=['year','month']+[k+'_'+f for k in KINDS for f in ('quantity','tariff','amount')]+['visits','youth','scheduled_days','actual_days']
LABEL={'electric':'전기','gas':'도시가스','water':'수도'}
def num(v,integer=False):
 if v is None or (isinstance(v,str) and not v.strip()):return None
 if isinstance(v,bool):raise ValueError('숫자 입력 오류')
 try: n=float(v)
 except (ValueError,TypeError):raise ValueError('숫자 입력 오류')
 ensure_num(n,integer)
 if n>10**13:raise ValueError('허용 범위 초과')
 return int(n) if integer else n
def normalize(row):
 y,m=num(row.get('year'),True),num(row.get('month'),True)
 if y is None or not 2027<=y<=2100 or m is None or not 1<=m<=12:raise ValueError('2027년 이후 올바른 월을 입력하세요.')
 out={'year':y,'month':m,**{k:num(row.get(k),True) for k in FIELDS[-4:]}}
 for k in KINDS:
  q,t,a=[num(row.get(k+'_'+f),f=='amount') for f in ('quantity','tariff','amount')]
  out[k]={'quantity':q,'official_tariff':t,'amount':a,'effective_rate':a/q if a is not None and q else None}
 if not any(out[k]['amount'] is not None for k in KINDS) and not any(out[k] is not None for k in FIELDS[-4:]):raise ValueError('입력된 실적이 없습니다.')
 return out
def serialize(c,row):
 r=dict(row)
 r.update(dict(c.execute('SELECT * FROM operations_item WHERE revision_id=?',(r['id'],)).fetchone()))
 r['utility']={x['kind']:dict(x) for x in c.execute('SELECT * FROM utility_item WHERE revision_id=?',(r['id'],))}
 r['events']=[dict(x) for x in c.execute('SELECT state,actor,reason,created_at FROM status_event WHERE revision_id=? ORDER BY id',(r['id'],))]
 return r
def snapshot(c):
 approved=[serialize(c,r) for r in c.execute('SELECT * FROM approved_latest ORDER BY year,month')]
 analytics=json.loads((DATA_ROOT/'analytics_v05.json').read_text())
 ops=build_ops(approved,analytics['weather_monthly'])
 for a in ops['alerts']:
  a['events']=[dict(x) for x in c.execute('SELECT * FROM review_event WHERE alert_key=? ORDER BY id',(a['id'],))]
  a['state']=a['events'][-1]['state'] if a['events'] else 'open'
 goals=[]
 for g in c.execute('SELECT * FROM goal_revision ORDER BY id DESC'):
  key=tuple(g[k] for k in ('year','kind','metric'))
  if any(tuple(x[k] for k in ('year','kind','metric'))==key for x in goals):continue
  gd=dict(g);gd['progress']=goal_progress(approved,gd)
  gd['history']=[dict(x) for x in c.execute('SELECT * FROM goal_revision WHERE facility_id=? AND year=? AND kind=? AND metric=? ORDER BY id DESC',(g['facility_id'],*key))]
  goals.append(gd)
 return {'approved':approved,
 'revisions':[serialize(c,r) for r in c.execute('SELECT * FROM revision_status WHERE year>=2027 ORDER BY year DESC,month DESC,revision DESC')],
 'forecast':[dict(r) for r in c.execute('SELECT * FROM forecast_month ORDER BY year,month')],
 'equipment':[{**dict(r),'repairs':[dict(x) for x in c.execute('SELECT * FROM repair WHERE equipment_id=? ORDER BY id DESC',(r['id'],))]} for r in c.execute('SELECT * FROM equipment ORDER BY id')],
 'solar':[dict(r) for r in c.execute('SELECT * FROM solar_daily ORDER BY observed_date DESC')],
 'weather_count':c.execute('SELECT count(*) FROM weather_daily').fetchone()[0],
 'analytics':analytics,'operations':ops,'goals':goals}
def rows_from_upload(name,data):
 raw=base64.b64decode(data,validate=True)
 if len(raw)>2_000_000:raise ValueError('2MB 이하 파일만 지원')
 if name.lower().endswith('.xlsx'):
  from openpyxl import load_workbook
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   if sum(x.file_size for x in z.infolist())>20_000_000:raise ValueError('압축 해제 크기 초과')
  wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=False)
  try:
   ws=wb.active
   if ws.max_column>len(FIELDS) or ws.max_row>501:raise ValueError('열 또는 행 수 초과')
   rows=list(ws.values)
  finally:wb.close()
 elif name.lower().endswith('.csv'):
  try:s=raw.decode('utf-8-sig')
  except UnicodeDecodeError:s=raw.decode('cp949')
  rows=list(csv.reader(io.StringIO(s)))
 else:raise ValueError('CSV 또는 XLSX 파일만 지원')
 if not rows or list(rows[0])!=FIELDS:raise ValueError('V0.4 양식의 열 이름과 순서를 맞춰 주세요.')
 clean=[];seen=set()
 for i,row in enumerate(rows[1:],2):
  if all(x is None or str(x).strip()=='' for x in row):continue
  if len(row)!=len(FIELDS):raise ValueError(f'{i}행 열 개수 오류')
  try:r=normalize(dict(zip(FIELDS,row)))
  except (ValueError,TypeError) as ex:raise ValueError(f'{i}행: {ex}') from ex
  key=(r['year'],r['month'])
  if key in seen:raise ValueError(f'{i}행 월 중복')
  seen.add(key);clean.append(r)
 if not clean or len(clean)>500:raise ValueError('1~500행 범위로 입력하세요.')
 return clean
def latest(c,y,m):
 return c.execute('SELECT * FROM revision_status WHERE facility_id=? AND year=? AND month=? ORDER BY revision DESC LIMIT 1',('sosa',y,m)).fetchone()
def save_draft(c,r,actor,role,expected=None):
 prior=latest(c,r['year'],r['month'])
 if prior and prior['id']!=expected:raise ValueError('이미 등록된 월입니다. 목록에서 해당 최신 자료를 불러와 수정하세요.')
 if prior and prior['state']=='submitted':raise ValueError('검토 중인 자료는 수정할 수 없습니다.')
 if prior and prior['state'] in ('draft','rejected') and prior['created_by']!=actor:raise PermissionError('다른 담당자의 임시·반려 자료는 수정할 수 없습니다.')
 if not prior and expected is not None:raise ValueError('원본 변경됨')
 return new_revision(c,'sosa',r,actor,role)
def mutate(c,path,p,identity):
 actor,role=identity['username'],identity['role']
 if role not in ('editor','reviewer'):raise PermissionError('업무 수정 권한 없음')
 if path in ('/api/draft','/api/import','/api/solar') and role!='editor':raise PermissionError('입력 담당자만 가능합니다.')
 if role is None:raise PermissionError('검증 역할을 선택하세요.')
 with atomic(c):
  if path=='/api/draft':
   return {'id':save_draft(c,normalize(p['record']),actor,role,p.get('expected'))}
  if path=='/api/import':
   if role!='editor':raise PermissionError('입력 담당자만 가능합니다.')
   rows=rows_from_upload(p['name'],p['data'])
   conflicts=[f"{r['year']}-{r['month']:02}" for r in rows if latest(c,r['year'],r['month'])]
   if conflicts:raise ValueError('기존 월 포함: '+', '.join(conflicts)+' / 일괄 등록 취소')
   if p.get('preview'):
    c.execute('SAVEPOINT preview_validation')
    try:
     for r in rows:save_draft(c,r,actor,role)
    finally:
     c.execute('ROLLBACK TO preview_validation');c.execute('RELEASE preview_validation')
    return {'preview':rows}
   ids=[save_draft(c,r,actor,role) for r in rows]
   return {'count':len(ids)}
  if path=='/api/transition':
   rid=int(p['id']);r=c.execute('SELECT * FROM revision_status WHERE id=?',(rid,)).fetchone()
   if not r or r['year']<2027 or latest(c,r['year'],r['month'])['id']!=rid:raise ValueError('최신 신규 자료만 처리할 수 있습니다.')
   reason=str(p.get('reason') or '').strip()
   transition(c,rid,p['state'],actor,role,reason or None);return {'id':rid}
  if path=='/api/review_alert':
   a=next((x for x in snapshot(c)['operations']['alerts'] if x['id']==p.get('alert_id')),None)
   if not a:raise ValueError('현재 승인 자료의 검토 대상이 아닙니다.')
   state=p.get('state');note=str(p.get('note') or '').strip()
   allowed={('open','checking'):'editor',('checking','resolved'):'reviewer',('resolved','reopened'):'reviewer',('reopened','checking'):'editor'}
   if allowed.get((a['state'],state))!=role:raise PermissionError('역할 또는 상태 전이를 확인하세요.')
   if not 1<=len(note)<=1000:raise ValueError('검토 내용 또는 조치 결과를 입력하세요 (1000자 이하).')
   c.execute('INSERT INTO review_event(alert_key,state,actor,note) VALUES(?,?,?,?)',(a['id'],state,actor,note))
   return {'alert_id':a['id'],'state':state}
  if path=='/api/goal':
   if role!='reviewer':raise PermissionError('검토자 검증 역할만 목표를 등록할 수 있습니다.')
   y=num(p.get('year'),True);b=num(p.get('baseline_year'),True);pct=num(p.get('reduction_pct'))
   k=p.get('kind');metric=p.get('metric');note=str(p.get('note') or '').strip()
   if y is None or b is None or not 2027<=y<=2100 or not 2017<=b<y or pct is None or not 0<pct<=50 or k not in KINDS or metric not in ('amount','quantity') or not 1<=len(note)<=1000:raise ValueError('목표 설정값을 확인하세요.')
   approved=[serialize(c,r) for r in c.execute('SELECT * FROM approved_latest')]
   g={'year':y,'baseline_year':b,'reduction_pct':pct,'kind':k,'metric':metric}
   progress=goal_progress(approved,g)
   if progress['annual_base'] is None or progress['annual_base']<=0:raise ValueError('기준 연도가 완전한 고지·사용량 자료를 갖추어야 합니다.')
   prior=c.execute('SELECT id FROM goal_revision WHERE facility_id=? AND year=? AND kind=? AND metric=? ORDER BY id DESC LIMIT 1',('sosa',y,k,metric)).fetchone()
   if prior and p.get('expected')!=prior['id']:raise ValueError('기존 목표가 있습니다. 최신 목표를 불러와 수정하세요.')
   if not prior and p.get('expected') is not None:raise ValueError('기존 목표를 확인할 수 없습니다.')
   rid=c.execute('INSERT INTO goal_revision(facility_id,year,kind,metric,baseline_year,reduction_pct,baseline_snapshot,actor,note) VALUES(?,?,?,?,?,?,?,?,?)',('sosa',y,k,metric,b,pct,json.dumps({'values':progress['baseline_values'],'unexpected':progress['baseline_unexpected_months']}),actor,note)).lastrowid
   return {'id':rid}
  if path=='/api/solar':
   if role!='editor':raise PermissionError('입력 담당자만 가능합니다.')
   dt=datetime.date.fromisoformat(p['date'])
   if not 2017<=dt.year<=2100:raise ValueError('날짜 범위 오류')
   g,s=num(p.get('generation')),num(p.get('self_consumed'))
   if g is None or (s is not None and s>g):raise ValueError('발전량 및 자가소비량을 확인하세요.')
   src=str(p.get('source') or '').strip()
   if not src or len(src)>200:raise ValueError('출처를 입력하세요 (200자 이하).')
   if c.execute('SELECT 1 FROM solar_daily WHERE facility_id=? AND observed_date=?',('sosa',dt.isoformat())).fetchone():raise ValueError('이미 등록된 일자입니다. 원본을 보존하기 위해 덮어쓰지 않습니다.')
   c.execute('INSERT INTO solar_daily VALUES(?,?,?,?,?)',('sosa',dt.isoformat(),g,s,src));return {'date':dt.isoformat()}
  raise ValueError('지원하지 않는 기능')
def scoped_snapshot(c,identity):
 state=snapshot(c);role=identity['role'];user=identity['username']
 if role=='editor':state['revisions']=[r for r in state['revisions'] if r['created_by']==user or r['state']=='approved']
 elif role=='reviewer':state['revisions']=[r for r in state['revisions'] if r['state']!='draft']
 else:
  state['revisions']=[r for r in state['revisions'] if r['state']=='approved']
  for a in state['operations']['alerts']:a['events']=[]
 return state
def make_server(c,port=8765):
 login_token=secrets.token_urlsafe(32);sessions=Sessions()
 class Handler(BaseHTTPRequestHandler):
  def respond(self,status,data,typ='application/json; charset=utf-8',cookie=None):
   if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
   self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'")
   if cookie:self.send_header('Set-Cookie',cookie)
   self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
  def valid_host(self):return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
  def sid(self):
   try:
    jar=SimpleCookie();jar.load(self.headers.get('Cookie',''));return jar['ecoon_sid'].value if 'ecoon_sid' in jar else ''
   except CookieError:return ''
  def identity(self):return sessions.get(c,self.sid())
  def do_GET(self):
   if not self.valid_host():return self.respond(403,{'error':'local only'})
   identity=self.identity()
   if self.path=='/':
    if identity:
     boot={'token':identity['csrf'],'preview':False,'identity':{k:identity[k] for k in ('username','display_name','role')}}
     page=(ROOT/'web/index.html').read_text().replace('__BOOT__',json.dumps(boot,ensure_ascii=False).replace('<','\\u003c'))
    else:page=(ROOT/'web/login.html').read_text().replace('__LOGIN_TOKEN__',json.dumps(login_token))
    return self.respond(200,page.encode(),'text/html; charset=utf-8')
   if not identity:return self.respond(401,{'error':'로그인 필요'})
   if self.path=='/api/state':return self.respond(200,scoped_snapshot(c,identity))
   if self.path=='/template.csv':
    body=('\ufeff'+','.join(FIELDS)+'\r\n').encode();return self.respond(200,body,'text/csv; charset=utf-8')
   return self.respond(404,{'error':'not found'})
  def do_POST(self):
   origin=self.headers.get('Origin')
   if not self.valid_host() or (origin and origin not in {f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}):return self.respond(403,{'error':'local request denied'})
   identity=self.identity()
   expected=login_token if self.path=='/api/login' else identity['csrf'] if identity else None
   if self.path!='/api/login' and not identity:return self.respond(401,{'error':'로그인 필요'})
   if not expected or not secrets.compare_digest(self.headers.get('X-Ecoon-Token',''),expected):return self.respond(403,{'error':'요청 토큰 오류'})
   try:
    length=int(self.headers.get('Content-Length','0'))
    if not 0<length<=(4096 if self.path=='/api/login' else 3_000_000):raise ValueError('요청 크기 초과')
    p=json.loads(self.rfile.read(length))
    if self.path=='/api/login':
     username=p.get('username','');password=p.get('password','')
     if not isinstance(username,str) or len(username)>64:raise ValueError('계정 형식 오류')
     if sessions.blocked(username):return self.respond(429,{'error':'잠시 후 다시 시도하세요.'})
     row=verify(c,username,password)
     if row is None:
      sessions.fail(username);return self.respond(401,{'error':'계정 또는 비밀번호를 확인하세요.'})
     sessions.revoke(self.sid());sid,_=sessions.issue(row)
     # HTTP loopback only. Secure cookie / HTTPS required before network deployment.
     return self.respond(200,{'ok':True},cookie='ecoon_sid='+sid+'; Path=/; HttpOnly; SameSite=Strict')
    if self.path=='/api/logout':
     sessions.revoke(self.sid());return self.respond(200,{'ok':True},cookie='ecoon_sid=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict')
    result=mutate(c,self.path,p,identity=identity);return self.respond(200,result)
   except PermissionError as ex:return self.respond(403,{'error':str(ex)})
   except (ValueError,KeyError,TypeError,sqlite3.IntegrityError,zipfile.BadZipFile) as ex:return self.respond(400,{'error':str(ex)})
   except ImportError:return self.respond(400,{'error':'필요 패키지 설치 확인'})
   except Exception:return self.respond(500,{'error':'처리 오류. 원본은 변경되지 않았습니다.'})
 return HTTPServer(('127.0.0.1',port),Handler)
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--db',default=str(DATA_ROOT/'ecoon.sqlite'));p.add_argument('--port',type=int,default=8765);p.add_argument('--backup-dir');p.add_argument('--no-periodic-backup',action='store_true',help='isolated automated test only');a=p.parse_args()
 for filename in ('data.json','analytics_v05.json','weather_reanalysis.json'):
  if not (DATA_ROOT/filename).is_file():p.error('비공개 자료 누락: '+filename+' (ECOON_DATA_DIR 설정 확인)')
 dbpath=Path(a.db).resolve();c=open_db(dbpath)
 if os.name=='posix':os.chmod(dbpath,0o600)
 seed(c,DATA_ROOT/'data.json');seed_weather(c,DATA_ROOT/'weather_reanalysis.json');server=make_server(c,a.port)
 print(f'ECO:ON V0.7 로컬 검증 서버 http://127.0.0.1:{server.server_port} (종료 Ctrl+C)',flush=True)
 periodic=None if a.no_periodic_backup else start_periodic(dbpath,a.backup_dir or dbpath.parent/'backups',DATA_ROOT)
 try:server.serve_forever()
 finally:
  if periodic:periodic[0].set();periodic[1].join(2)
  server.server_close();c.close()
