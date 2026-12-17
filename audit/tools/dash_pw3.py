import sys
from playwright.sync_api import sync_playwright
OUT = '/w/result/audit/screens/stage-2/'; mode = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in (('phone', 375, 812), ('desk', 1280, 900)):
        page = b.new_context(viewport={'width': w, 'height': h}).new_page()
        page.goto('http://localhost:18400/dashboard'); page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(1000)
        n = page.eval_on_selector('[data-testid=exposures]', 'e=>e.children.length')
        print(name, mode, 'rows', n, 'scroll', page.evaluate('[document.documentElement.scrollWidth, innerWidth]'))
        print(name, 'summary', page.eval_on_selector_all('[data-testid^=summary-]', 'es=>es.map(e=>e.dataset.testid+"="+e.innerText)'))
        txt = page.inner_text('body'); print(name, 'text tail:', repr(txt[-400:]))
        page.screenshot(path=OUT + f'{name}-09-{mode}.png'); page.screenshot(path=OUT + f'{name}-09-{mode}-full.png', full_page=True)
        if mode == 'big':
            page.select_option('[data-testid=exposures-ecosystem]', 'heron'); page.wait_for_timeout(500)
            print(name, 'heron rows', page.eval_on_selector('[data-testid=exposures]', 'e=>e.children.length'))
            print(name, 'act-first items', page.evaluate('document.body.innerText.match(/Exploited/g).length'))
    b.close()
