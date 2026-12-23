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
  assert page.locator('#systemCards .metric').count()==2
  assert page.locator('#cadTable tbody tr').count()==2
  page.select_option('#cadFilter','05 복사냉난방')
  assert page.locator('#cadTable tbody tr').count()==1
  assert '가상 B.dwg' in page.locator('#cadTable').inner_text()
  page.select_option('#impactAsset','EX-2')
  assert page.locator('#impactTable tbody tr').count()==2
  assert '가상 미확인' in page.locator('#impactNotes').inner_text()
  page.locator('#impactTable tbody button').nth(1).click()
  assert page.locator('#mapFilter').input_value()=='EX-2'
  assert '가상 C' in page.locator('#mapSelection').inner_text()
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  assert not errors,errors
  assert not network,network
  page.close();print('PASS V0.26',width)
 b.close()
