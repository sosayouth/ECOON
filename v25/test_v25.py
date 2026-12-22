from pathlib import Path
from playwright.sync_api import sync_playwright
p=Path(__file__).resolve().parent/'synthetic.html'
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--no-sandbox'])
 for width in (1280,390):
  page=b.new_page(viewport={'width':width,'height':900})
  errors=[];network=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.on('request',lambda r:network.append(r.url) if r.url.startswith(('http:','https:')) else None)
  page.goto(p.as_uri())
  page.locator('nav button[data-tab="assets"]').click()
  assert page.locator('.map-pin').count()==2
  assert page.locator('.map-pin.candidate').count()==1
  page.select_option('#mapFilter','EX-2')
  assert page.locator('.map-pin').count()==1
  page.locator('.map-pin').click()
  assert page.locator('#asset').input_value()=='EX-2'
  assert '현장 확인 후보' in page.locator('#mapSelection').inner_text()
  page.locator('#floorTabs button').nth(1).click()
  assert page.locator('.map-pin').count()==1 and page.locator('.map-pin.candidate').count()==0
  assert '가상 확인 필요' in page.locator('#mapNotes').inner_text()
  page.locator('#mapTable tbody button').click()
  assert '실명 일치' in page.locator('#mapSelection').inner_text()
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  assert not errors,errors
  assert not network,network
  page.close();print('PASS V0.25',width)
 b.close()
