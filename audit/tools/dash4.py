import sys
from playwright.sync_api import sync_playwright
URL = sys.argv[1]; mode = sys.argv[2]
OUT = '/w/result/audit/screens/stage-4/4be-' + mode + '-'
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in (('phone', 375, 812), ('desk', 1280, 900)):
        ctx = b.new_context(viewport={'width': w, 'height': h}); page = ctx.new_page()
        page.goto(URL + '/dashboard'); page.wait_for_timeout(500)
        page.screenshot(path=OUT + f'{name}-01-before.png')
        if mode == 'main':
            page.fill('[data-testid=dashboard-token]', 'wrong-token'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(800)
            print(name, 'wrong token error:', repr(page.inner_text('[data-testid=dashboard-error]')))
            page.screenshot(path=OUT + f'{name}-02-wrong-token.png')
        page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(1200)
        print(name, 'rows', page.eval_on_selector('[data-testid=exposures]', 'e=>e.children.length'), 'scroll', page.evaluate('[document.documentElement.scrollWidth, innerWidth]'))
        print(name, 'summary', page.eval_on_selector_all('[data-testid^=summary-]', 'es=>es.map(e=>e.dataset.testid+"="+e.innerText)'))
        txt = page.inner_text('body'); print(name, 'TEXT:\n' + txt[:2500]); print('...TAIL:', repr(txt[-300:]))
        print(name, 'stray leading dot lines:', [l for l in txt.split('\n') if l.strip().startswith('·')][:5])
        page.screenshot(path=OUT + f'{name}-03-open.png'); page.screenshot(path=OUT + f'{name}-04-open-full.png', full_page=True)
        if mode == 'main':
            opts = page.eval_on_selector_all('[data-testid=exposures-ecosystem] option', 'o=>o.map(x=>x.value)'); print(name, 'eco options', opts)
            page.select_option('[data-testid=exposures-ecosystem]', opts[1]); page.wait_for_timeout(600)
            print(name, 'filtered rows', page.eval_on_selector('[data-testid=exposures]', 'e=>e.children.length'))
            page.screenshot(path=OUT + f'{name}-05-filter.png')
            page.select_option('[data-testid=exposures-ecosystem]', opts[0]); page.wait_for_timeout(400)
            # unreachable: go offline then refresh
            ctx.set_offline(True); page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(1500)
            print(name, 'offline error:', repr(page.inner_text('[data-testid=dashboard-error]')))
            print(name, 'summary after failed read', page.eval_on_selector_all('[data-testid^=summary-]', 'es=>es.map(e=>e.dataset.testid+"="+e.innerText+" "+(e.className||"")+" "+(e.title||""))'))
            page.screenshot(path=OUT + f'{name}-06-unreachable.png'); page.screenshot(path=OUT + f'{name}-07-unreachable-full.png', full_page=True)
            ctx.set_offline(False); page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(1200)
            page.screenshot(path=OUT + f'{name}-08-recovered.png')
        for kw in ('accepted', 'amended', 'withdrawn', 'Act first', 'show all', 'next 50', 'trend', 'late'):
            print(name, 'mentions', kw, txt.lower().count(kw.lower()))
        ctx.close()
    b.close()
