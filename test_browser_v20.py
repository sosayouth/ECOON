"""Browser test of diagnostic page. HTTP routes intercepted, no real auth request."""
from pathlib import Path
import json,tempfile,hashlib,base64,re
from playwright.sync_api import sync_playwright,expect
s=(Path(__file__).parent/'web/auth_check_v20.html').read_text()
s=s.replace("const CONFIG={enabled:false,url:'',key:''};","const CONFIG={enabled:true,url:'https://synthetic.supabase.co',key:'sb_publishable_synthetic'};")
h=base64.b64encode(hashlib.sha256(re.search(r'<script>(.*?)</script>',s,re.S).group(1).encode()).digest()).decode()
s=s.replace('<!-- CSP_V20 -->',f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\';script-src \'sha256-{h}\';style-src \'unsafe-inline\';connect-src https://synthetic.supabase.co;form-action \'none\';base-uri \'none\'">')
with tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
 path=Path(tmp)/'test.html';path.write_text(s)
 browser=p.chromium.launch()
 for width in [1440,390]:
  page=browser.new_page(viewport={'width':width,'height':844})
  calls=[];errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  def route(r):
   u=r.request.url;calls.append(u)
   if r.request.method=='OPTIONS':
    r.fulfill(status=204,headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'*','Access-Control-Allow-Methods':'GET,POST,OPTIONS'});return
   values={'/auth/v1/token?grant_type=password':{'access_token':'synthetic','expires_in':3600,'user':{'id':'demo'}},'/auth/v1/user':{'id':'demo'},'/rest/v1/rpc/my_membership':{'facility':'sosa','role':'admin'},'/rest/v1/rpc/approved_report':[]}
   prefix='https://synthetic.supabase.co'
   assert u.startswith(prefix) and u[len(prefix):] in values,u
   r.fulfill(status=200,headers={'Access-Control-Allow-Origin':'*'},content_type='application/json',body=json.dumps(values[u[len(prefix):]]))
  page.route('https://synthetic.supabase.co/**',route)
  page.goto(path.as_uri())
  page.locator('#email').fill('dummy@example.invalid');page.locator('#password').fill('synthetic');page.locator('#signin').click()
  expect(page.locator('#result')).to_be_visible();expect(page.locator('#authcheck')).to_have_text('정상');expect(page.locator('#report')).to_have_text('0개월')
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
  page.locator('#logout').click();expect(page.locator('#result')).to_be_hidden();expect(page.locator('#membership')).to_have_text('—')
  assert not errors,errors
  page.close()
 browser.close()
print('PASS V0.20 Chromium desktop/mobile login and report diagnostic (network mocked)')
