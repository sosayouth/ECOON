"""Loopback-only worksheet validation UI; no data storage, cloud requests, or writes."""
import base64,json,secrets
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
from monthly_v21 import template,preview,read_input,check_rows
ROOT=Path(__file__).parent

def create_server(port=0):
 token=secrets.token_urlsafe(32)
 class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,payload,ctype='application/json',extra=None):
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'");self.send_header('Content-Length',str(len(payload)))
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers();self.wfile.write(payload)
    def j(self,status,data):self.reply(status,json.dumps(data,ensure_ascii=False).encode())
    def validhost(self):return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_GET(self):
        if not self.validhost():return self.j(403,{'error':'접근 제한'})
        if self.path=='/':return self.reply(200,(ROOT/'web/monthly_v21.html').read_bytes(),'text/html; charset=utf-8')
        if self.path=='/app.js':return self.reply(200,(ROOT/'web/monthly_v21.js').read_bytes(),'text/javascript; charset=utf-8')
        if self.path=='/app.css':return self.reply(200,(ROOT/'web/monthly_v21.css').read_bytes(),'text/css; charset=utf-8')
        if self.path=='/token':return self.j(200,{'token':token})
        if self.path=='/template.xlsx':return self.reply(200,template(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',{'Content-Disposition':'attachment; filename=ECOON_monthly_template.xlsx'})
        return self.j(404,{'error':'경로 없음'})
    def do_POST(self):
        if not self.validhost() or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}' or self.headers.get('X-Ecoon-Token')!=token:return self.j(403,{'error':'접근 제한'})
        if self.path!='/preview':return self.j(404,{'error':'경로 없음'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 1<=n<=2_700_000 or self.headers.get_content_type()!='application/json':raise ValueError('요청 크기 또는 형식 오류')
            d=json.loads(self.rfile.read(n))
            if set(d)=={'name','data'}:rows=read_input(d['name'],base64.b64decode(d['data'],validate=True))
            elif set(d)=={'record'} and isinstance(d['record'],dict):rows=check_rows([(2,d['record'])])
            else:raise ValueError('입력 형식 오류')
            return self.j(200,preview(rows))
        except (ValueError,TypeError,KeyError,AttributeError) as e:return self.j(400,{'error':str(e)[:250]})
 return HTTPServer(('127.0.0.1',port),Handler)
if __name__=='__main__':
 srv=create_server();print(f'http://127.0.0.1:{srv.server_port}/',flush=True)
 try:srv.serve_forever()
 except KeyboardInterrupt:pass
 finally:srv.server_close()
