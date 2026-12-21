"""Local-only account store. OS administrator provisions accounts, no self registration."""
from pathlib import Path
import sys,hashlib,hmac,secrets,re,time,getpass,os
from collections import deque
ROOT=Path(__file__).parent
sys.path.insert(0,str(ROOT/'db'))
from local_db import open_db,atomic
ROLES=('editor','reviewer','viewer','admin')
def password_digest(password,salt):
 return hashlib.scrypt(password.encode('utf-8'),salt=bytes.fromhex(salt),n=2**17,r=8,p=1,dklen=32,maxmem=256*1024*1024).hex()
def validate(username,password,display_name,role):
 if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,63}',username) or username=='legacy-import':raise ValueError('계정명: 영문 소문자·숫자·일부 기호 3~64자')
 if not isinstance(password,str) or not 12<=len(password)<=128:raise ValueError('비밀번호 12~128자')
 if not 1<=len(display_name.strip())<=80 or role not in ROLES:raise ValueError('이름·역할 오류')
def create_account(c,username,password,display_name,role):
 validate(username,password,display_name,role)
 salt=secrets.token_hex(16);digest=password_digest(password,salt)
 with atomic(c):
  c.execute('INSERT INTO local_account(username,display_name,role,salt,password_hash,active) VALUES(?,?,?,?,?,1)',(username,display_name.strip(),role,salt,digest))
  c.execute('INSERT INTO account_event(username,action,actor) VALUES(?,?,?)',(username,'created','local-os-admin'))
def change_account(c,username,*,password=None,active=None,role=None):
 row=c.execute('SELECT * FROM local_account WHERE username=?',(username,)).fetchone()
 if row is None:raise ValueError('계정 없음')
 updates={}
 if password is not None:
  validate(username,password,row['display_name'],row['role']);salt=secrets.token_hex(16)
  updates.update(salt=salt,password_hash=password_digest(password,salt))
 if active is not None:updates['active']=int(bool(active))
 if role is not None:
  if role not in ROLES:raise ValueError('역할 오류')
  updates['role']=role
 if not updates:raise ValueError('변경 항목 없음')
 with atomic(c):
  c.execute('UPDATE local_account SET '+','.join(k+'=?' for k in updates)+',generation=generation+1 WHERE username=?',(*updates.values(),username))
  c.execute('INSERT INTO account_event(username,action,actor) VALUES(?,?,?)',(username,'changed:'+','.join(k for k in updates if k!='salt' and k!='password_hash')+ (' password-reset' if password is not None else ''),'local-os-admin'))
def verify(c,username,password):
 if not isinstance(username,str) or not isinstance(password,str) or len(username)>64 or len(password)>128:return None
 row=c.execute('SELECT * FROM local_account WHERE username=?',(username,)).fetchone()
 # Perform comparable work even for unknown account.
 salt=row['salt'] if row else '00'*16
 candidate=password_digest(password,salt)
 if not hmac.compare_digest(candidate,row['password_hash'] if row else '00'*32) or not row or not row['active']:return None
 return row
class Sessions:
 def __init__(self,clock=time.monotonic):
  self.clock=clock;self.entries={};self.failures=deque();self.global_failures=deque()
 def blocked(self,username):
  now=self.clock()
  while self.failures and now-self.failures[0][0]>=300:self.failures.popleft()
  return sum(1 for _,u in self.failures if u==username)>=5 or len(self.failures)>=20
 def fail(self,username):
  self.failures.append((self.clock(),str(username)[:64]))
 def issue(self,row):
  now=self.clock()
  for k in list(self.entries):
   e=self.entries[k]
   if now-e['last']>1800 or now-e['created']>28800:del self.entries[k]
  if len(self.entries)>=200:raise PermissionError('세션 한도')
  sid=secrets.token_urlsafe(32);self.entries[sid]={'user':row['username'],'generation':row['generation'],'created':now,'last':now,'csrf':secrets.token_urlsafe(32)}
  return sid,self.entries[sid]
 def get(self,c,sid):
  e=self.entries.get(sid);now=self.clock()
  if not e:return None
  row=c.execute('SELECT * FROM local_account WHERE username=?',(e['user'],)).fetchone()
  if not row or not row['active'] or row['generation']!=e['generation'] or now-e['last']>1800 or now-e['created']>28800:
   self.entries.pop(sid,None);return None
  e['last']=now
  return {'username':row['username'],'display_name':row['display_name'],'role':row['role'],'csrf':e['csrf']}
 def revoke(self,sid):self.entries.pop(sid,None)
def main():
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--db',default=str(ROOT/'ecoon.sqlite'));sub=p.add_subparsers(dest='cmd',required=True)
 a=sub.add_parser('create');a.add_argument('username');a.add_argument('role',choices=ROLES);a.add_argument('display_name')
 for name in ('reset','disable','enable'):
  a=sub.add_parser(name);a.add_argument('username')
 a=sub.add_parser('role');a.add_argument('username');a.add_argument('role',choices=ROLES)
 sub.add_parser('list')
 a=p.parse_args();c=open_db(a.db)
 if os.name=='posix':os.chmod(a.db,0o600)
 try:
  if a.cmd in ('create','reset'):
   pw=getpass.getpass('새 비밀번호 (12자 이상): ');pw2=getpass.getpass('다시 입력: ')
   if pw!=pw2:raise ValueError('비밀번호 불일치')
   if a.cmd=='create':create_account(c,a.username,pw,a.display_name,a.role)
   else:change_account(c,a.username,password=pw)
  elif a.cmd in ('disable','enable'):change_account(c,a.username,active=a.cmd=='enable')
  elif a.cmd=='role':change_account(c,a.username,role=a.role)
  else:
   for r in c.execute('SELECT username,display_name,role,active FROM local_account ORDER BY username'):print(*r)
 finally:c.close()
if __name__=='__main__':main()
