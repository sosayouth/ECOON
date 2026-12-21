"""Consistent SQLite snapshot + private immutable source files, verified restore to new folder."""
import sqlite3,hashlib,json,zipfile,datetime,os,tempfile,threading,time
from pathlib import Path
ROOT=Path(__file__).parent
PRIVATE_FILES=('data.json','analytics_v05.json','weather_reanalysis.json')
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def verify_db(path):
 c=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
 try:
  if c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or c.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('DB 검사 실패')
 finally:c.close()
def backup(db,outdir,source_dir=ROOT):
 db=Path(db).resolve();outdir=Path(outdir).resolve();outdir.mkdir(parents=True,exist_ok=True,mode=0o700)
 if not db.is_file():raise ValueError('백업 원본 DB 없음')
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
 out=outdir/('ECOON_'+stamp+'.zip')
 with tempfile.TemporaryDirectory(dir=outdir) as tmp:
  tmp=Path(tmp);copy=tmp/'ecoon.sqlite'
  src=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=20);dst=sqlite3.connect(copy)
  try:src.backup(dst)
  finally:src.close();dst.close()
  verify_db(copy)
  paths={'ecoon.sqlite':copy,**{k:Path(source_dir)/k for k in PRIVATE_FILES}}
  meta={'version':1,'created_utc':stamp,'files':{k:{'sha256':digest(p),'size':p.stat().st_size} for k,p in paths.items()}}
  pending=tmp/'backup.zip'
  with zipfile.ZipFile(pending,'w',compression=zipfile.ZIP_DEFLATED) as z:
   for k,p in paths.items():z.write(p,k)
   z.writestr('manifest.json',json.dumps(meta,ensure_ascii=False))
  os.chmod(pending,0o600)
  os.replace(pending,out)
 return out
def restore(path,target):
 target=Path(target).resolve()
 if target.exists():raise ValueError('복구 대상 폴더가 이미 존재합니다. 새 폴더를 선택하세요.')
 target.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
  tmp=Path(tmp);stage=tmp/'restored';stage.mkdir(mode=0o700)
  with zipfile.ZipFile(path) as z:
   expected={'ecoon.sqlite',*PRIVATE_FILES,'manifest.json'}
   if set(z.namelist())!=expected or len(z.namelist())!=len(expected):raise ValueError('백업 구성 파일 불일치')
   if sum(x.file_size for x in z.infolist())>200_000_000:raise ValueError('백업 크기 제한')
   meta=json.loads(z.read('manifest.json'))
   if meta['version']!=1 or set(meta['files'])!=expected-{'manifest.json'}:raise ValueError('백업 목록 오류')
   for k,info in meta['files'].items():
    raw=z.read(k)
    if len(raw)!=info['size'] or hashlib.sha256(raw).hexdigest()!=info['sha256']:raise ValueError('백업 무결성 오류: '+k)
    p=stage/k;p.write_bytes(raw);os.chmod(p,0o600)
  verify_db(stage/'ecoon.sqlite')
  # mkdir fails if another process creates target; no overwrites.
  target.mkdir(mode=0o700)
  try:
   for p in stage.iterdir():os.replace(p,target/p.name)
  except Exception:raise RuntimeError('새 복구 폴더로 이동 중 오류; 원본 DB 미변경')
 return target
def start_periodic(db,outdir,source_dir=ROOT,interval=86400):
 stop=threading.Event()
 def worker():
  while not stop.is_set():
   try:print('백업 완료: '+str(backup(db,outdir,source_dir)),flush=True)
   except Exception as e:print('백업 오류: '+str(e),flush=True)
   if stop.wait(interval):break
 thread=threading.Thread(target=worker,daemon=True);thread.start()
 return stop,thread
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
 b=sub.add_parser('backup');b.add_argument('db');b.add_argument('outdir');b.add_argument('--source-dir',default=str(ROOT))
 r=sub.add_parser('restore');r.add_argument('archive');r.add_argument('new_folder')
 a=p.parse_args()
 print(backup(a.db,a.outdir,a.source_dir) if a.cmd=='backup' else restore(a.archive,a.new_folder))
