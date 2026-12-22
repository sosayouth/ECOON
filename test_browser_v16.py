"""Real-browser acceptance test. Generated synthetic page only; no hosted project writes."""
import argparse,re,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from pypdf import PdfReader

ROOT=Path(__file__).parent

def report(page):
    return page.locator('#kpis .metric').first.locator('b')

# Read the known fixture independently without relying on displayed data.
def fixture_total():
    return sum(10000*m for m in range(1,5))+sum(8000*m for m in range(1,4))+sum(1000*m for m in (2,3))

def run():
    portal=ROOT/'web/portal_v15.html'
    assert portal.is_file() and 'const SOURCE={"private":false,' in portal.read_text()
    with sync_playwright() as p:
      browser=p.chromium.launch(headless=True)
      with tempfile.TemporaryDirectory() as tmp:
        page=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
        errors=[];network=[];security=[]
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.on('console',lambda m: security.append(m.text) if m.type=='error' and ('Content Security Policy' in m.text or 'Refused to' in m.text) else None)
        page.on('request',lambda r: network.append(r.url) if r.url.startswith(('http:','https:')) else None)
        page.goto(portal.resolve().as_uri(),wait_until='load')
        expect(report(page)).to_have_text(f'{fixture_total():,}원')
        expect(page.locator('#kpis .metric').first).to_contain_text('10/36')
        expect(page.locator('#monthly tr')).to_have_count(12)
        page.locator('#month').select_option('1')
        expect(report(page)).to_have_text('18,000원')
        page.locator('#month').select_option('0')
        # Actual embedded CSP and role workflow, no direct script injections.
        page.locator('[data-page="analysis"]').click()
        analysis=page.frame_locator('#f-analysis')
        expect(analysis.locator('#total')).to_have_text(f'{fixture_total():,}원')
        expect(analysis.locator('#forecastbody')).to_be_visible()
        print('PASS Chromium desktop home and analysis frame',flush=True)
        page.locator('[data-page="workflow"]').click()
        workflow=page.frame_locator('#f-workflow')
        expect(workflow.locator('#role')).to_be_visible()
        workflow.locator('#sample').click()
        workflow.locator('#save').click()
        expect(workflow.locator('#msg')).to_contain_text('임시저장')
        workflow.locator('[data-tab="queue"]').click()
        workflow.get_by_role('button',name='제출',exact=True).click()
        workflow.locator('#role').select_option('reviewer')
        workflow.get_by_role('button',name='승인',exact=True).click()
        page.locator('[data-page="home"]').click()
        # Source scopes must not mix. Approval remains a test only.
        expect(report(page)).to_have_text(f'{fixture_total():,}원')
        page.locator('#scope').select_option('lab')
        expect(report(page)).to_have_text('120,000원')
        expect(page.locator('#kpis .metric').first).to_contain_text('3/36')
        page.locator('[data-page="workflow"]').click()
        expect(workflow.locator('#rows')).to_contain_text('승인')
        print('PASS Chromium sandbox workflow: submit, approve, scope separation and retained state',flush=True)
        page.locator('[data-page="asset"]').click()
        asset=page.frame_locator('#f-asset')
        expect(asset.locator('#assetstats')).to_contain_text('2대')
        asset.locator('[data-tab="journal"]').click()
        asset.locator('#sample').click()
        asset.locator('#form button[type="submit"]').click()
        expect(asset.locator('#message')).to_contain_text('등록')
        asset.locator('[data-tab="solar"]').click()
        expect(asset.locator('#solarstats')).to_contain_text('120')
        page.locator('[data-page="home"]').click()
        expect(page.locator('#assetstatus')).to_contain_text('1건')
        print('PASS Chromium solar journal and parent count',flush=True)
        # PDF is generated with synthetic data only. Validate actual page dimensions and text.
        page.locator('#scope').select_option('history')
        page.locator('#year').select_option('2026')
        path=Path(tmp)/'report.pdf'
        page.pdf(path=str(path),prefer_css_page_size=True,print_background=True)
        pdf=PdfReader(path)
        assert 1<=len(pdf.pages)<=3,f'paper count {len(pdf.pages)}'
        for sheet in pdf.pages:
            assert abs(float(sheet.mediabox.width)-595.28)<5 and abs(float(sheet.mediabox.height)-841.89)<5,'A4 size'
        txt=''.join(s.extract_text() or '' for s in pdf.pages).replace(' ','')
        assert f'{fixture_total():,}' in txt or str(fixture_total()) in txt,'report amount absent'
        print(f'PASS Chromium A4 PDF {len(pdf.pages)} page(s)',flush=True)
        # Mobile viewport. Horizontal scrolling inside table is intentional; body should not widen.
        page.set_viewport_size({'width':390,'height':844})
        expect(page.locator('#heading')).to_be_visible()
        overflow=page.evaluate('''() => ({width:innerWidth,scroll:document.documentElement.scrollWidth, offenders:[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1 && !e.closest('.tablewrap,.nav')).map(e=>({tag:e.tagName,id:e.id,class:e.className,width:Math.round(e.getBoundingClientRect().width)})).slice(0,12)})''')
        assert overflow['scroll']<=overflow['width']+1,overflow
        page.locator('[data-page="workflow"]').click()
        expect(workflow.locator('#role')).to_be_visible()
        workflow.locator('[data-tab="entry"]').click()
        expect(workflow.locator('#sample')).to_be_visible()
        print('PASS Chromium mobile 390px navigation and no shell overflow',flush=True)
        assert not errors,errors
        assert not security,security
        assert not network,network
        print('PASS Chromium no script errors, CSP errors or HTTP network requests',flush=True)
        browser.close()

if __name__=='__main__':
    run()
