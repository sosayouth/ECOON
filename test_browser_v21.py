from playwright.sync_api import sync_playwright,expect
from monthly_v21_local import create_server
from test_monthly_v21 import fixture,GOOD
import threading
srv=create_server();th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch()
  for width in [1440,390]:
   page=browser.new_page(viewport={'width':width,'height':844})
   errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto(f'http://127.0.0.1:{srv.server_port}/')
   page.locator('#electric_amount').fill('100')
   page.get_by_role('button',name='직접 입력 검증').click()
   expect(page.locator('#result')).to_be_visible();expect(page.locator('#metrics')).to_contain_text('100원')
   page.locator('#file').set_input_files({'name':'fixture.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':fixture([GOOD])})
   page.locator('#upload').click();expect(page.locator('#metrics')).to_contain_text('120,000원');expect(page.locator('#rows')).to_contain_text('수도 고지금액 미입력')
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
   page.locator('#file').set_input_files({'name':'duplicate.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':fixture([GOOD,GOOD])})
   page.locator('#upload').click();expect(page.locator('#status')).to_contain_text('중복 월');expect(page.locator('#result')).to_be_hidden()
   assert not errors,errors
   page.close()
  browser.close()
finally:srv.shutdown();srv.server_close();th.join()
print('PASS V0.21 Chromium manual and actual XLSX upload, preview and invalid batch, desktop/mobile')
