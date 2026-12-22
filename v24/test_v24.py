from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright
import build_private,json
with TemporaryDirectory() as tmp:
    p=Path(tmp)/'test.html';p.write_text(build_private.build(build_private.fixture()))
    with sync_playwright() as pw:
        b=pw.chromium.launch(args=['--no-sandbox'])
        for width in (1280,390):
            page=b.new_page(viewport={'width':width,'height':900},accept_downloads=True)
            errors=[];network=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('request',lambda r:network.append(r.url) if r.url.startswith(('http:','https:')) else None)
            page.goto(p.as_uri())
            def nav(id):page.locator('nav button[data-tab="'+id+'"]').click()
            def overflow():assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert '100,000원' in page.locator('#energyMetrics').inner_text()
            overflow();nav('assets');assert 'EX-1' in page.locator('#priority').inner_text();overflow()
            nav('solar');assert '6 kWh' in page.locator('#solarMetrics').inner_text();assert '12 kWh' in page.locator('#solarMetrics').inner_text()
            page.select_option('#solarType','actual');assert page.locator('#dailyTable tbody tr').count()==1
            assert '미확인' in page.locator('#carbonMetrics').inner_text();page.fill('#selfConsumed','3');page.fill('#avoided','200');assert '600원' in page.locator('#carbonMetrics').inner_text()
            page.fill('#selfConsumed','7');assert '600원' not in page.locator('#carbonMetrics').inner_text();overflow()
            nav('draft');page.fill('#electric_amount','0');page.fill('#visits','10');page.fill('#days','31');page.locator('button[type=submit]').click();assert '초안' in page.locator('#draftTable tbody tr').first.inner_text()
            with page.expect_download() as dl: page.locator('#export').click()
            backup=Path(tmp)/f'draft{width}.json';dl.value.save_as(backup);raw=json.loads(backup.read_text());assert raw['drafts']['1']['electric']['amount']==0
            page.reload();nav('draft');page.locator('#backup').set_input_files(backup);assert '복원 완료' in page.locator('#draftStatus').inner_text();assert page.locator('#electric_amount').input_value()=='0'
            raw['drafts']['1']['electric']['amount']=-100;backup.write_text(json.dumps(raw));page.locator('#backup').set_input_files(backup);assert '복원 거부' in page.locator('#draftStatus').inner_text();assert page.locator('#electric_amount').input_value()=='0'
            overflow();assert not errors,errors;assert not network,network
            page.close();print('PASS V0.24',width)
        b.close()
