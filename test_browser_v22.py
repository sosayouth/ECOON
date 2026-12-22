from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from tempfile import TemporaryDirectory
from build_v22 import public_demo
from analytics_v22 import demo_payload
with TemporaryDirectory() as tmp,sync_playwright() as p:
 path=Path(tmp)/'demo.html';path.write_text(public_demo());browser=p.chromium.launch()
 for width in (1440,390):
  page=browser.new_page(viewport={'width':width,'height':900})
  errors=[];net=[];security=[]
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:net.append(r.url) if r.url.startswith(('http:','https:')) else None);page.on('console',lambda m:security.append(m.text) if m.type=='error' and ('Content Security Policy' in m.text or 'Refused to' in m.text) else None)
  page.goto(path.as_uri());expect(page.locator('#modebadge')).to_contain_text('온라인 체험')
  expect(page.locator('#notice')).to_contain_text('공개용 가상')
  page.locator('[data-page="budget"]').click();f=page.frame_locator('#f-budget')
  expect(f.locator('#coverage')).to_contain_text('분해 12/12개월')
  expect(f.locator('#solar')).to_contain_text('94,080원')
  prev=f.locator('#forecast').inner_text();f.locator('#rate').press('ArrowRight');assert prev!=f.locator('#forecast').inner_text()
  f.locator('#kind').select_option('gas');expect(f.locator('#comparetitle')).to_contain_text('도시가스')
  f.locator('#factor').select_option('visits');expect(f.locator('#scatter circle')).to_have_count(24)
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
  page.locator('[data-page="workflow"]').click();expect(page.frame_locator('#f-workflow').locator('#role')).to_be_visible()
  page.locator('[data-page="asset"]').click();expect(page.frame_locator('#f-asset').locator('#assetstats')).to_contain_text('2대')
  page.locator('[data-page="analysis"]').click();expect(page.frame_locator('#f-analysis').locator('#forecastbody')).to_be_visible()
  assert not errors,errors;assert not net,net;assert not security,security
  page.close()
 browser.close()
print('PASS V0.22 synthetic portal navigation, analysis interactive, desktop/mobile and no network')
