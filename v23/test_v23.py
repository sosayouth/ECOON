from pathlib import Path
from playwright.sync_api import sync_playwright
import os
page_path=Path(__file__).with_name('demo23.html').resolve()
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox'])
    for width in [1280,390]:
        page=browser.new_page(viewport={'width':width,'height':900})
        errors=[];network=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:network.append(r.url) if r.url.startswith(('http:','https:')) else None)
        page.goto(page_path.as_uri())
        def nav(name):page.locator('nav button[data-page="'+name+'"]').click()
        def check_overflow():
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),page.evaluate('document.documentElement.scrollWidth')
        assert '12/12' in page.locator('#energyMetrics').inner_text()
        assert '상관계수' in page.locator('#corr').inner_text()
        page.select_option('#kind','gas')
        page.select_option('#factor','hdd')
        assert page.locator('#scatter circle').count()==12
        check_overflow()
        nav('budget');base=page.locator('#budgetMetrics').inner_text();page.fill('#priceRate','20');assert base!=page.locator('#budgetMetrics').inner_text()
        page.fill('#budgetAmt','100');assert '초과' in page.locator('#budgetWarning').inner_text();check_overflow()
        nav('assets');assert page.locator('#asset option').count()==11
        page.select_option('#asset','GHP-3');assert '가상' in page.locator('#assetMetrics').inner_text()
        page.locator('#floor button').last.click();assert page.locator('#asset').input_value()=='EHP-2';assert page.locator('#priority tbody tr').count()==11;check_overflow()
        nav('solar');assert '계수 미확정' in page.locator('#esgMetrics').inner_text()
        page.fill('#efElectric','0.4');assert 'kgCO₂e' in page.locator('#esgMetrics').inner_text();check_overflow()
        nav('entry');page.fill('#entryVisits','100');page.fill('#entryDays','31');page.fill('#electric_quantity','100');page.fill('#electric_amount','0');page.locator('button[type=submit]').click();assert '저장 완료' in page.locator('#entryStatus').inner_text()
        assert '0원' in page.locator('#entryTable tbody tr').first.inner_text()
        page.select_option('#entryMonth','2');page.fill('#entryDays','31');page.locator('button[type=submit]').click();assert '오류' in page.locator('#entryStatus').inner_text()
        page.select_option('#entryMonth','1');assert page.locator('#electric_amount').input_value()=='0'
        check_overflow();nav('budget');assert '1/36' in page.locator('#budgetMetrics').inner_text()
        nav('energy');page.select_option('#kind','electric');page.select_option('#yr','2027');assert '1/12' in page.locator('#energyMetrics').inner_text()
        nav('entry');page.locator('#clearMonth').click();nav('budget');assert '0/36' in page.locator('#budgetMetrics').inner_text()
        assert not errors,errors
        assert not network,network
        page.close();print(f'PASS {width}px: analysis, forecast, asset selection, solar, validation, entry propagation, reset, no network, no errors, no horizontal overflow')
    browser.close()
