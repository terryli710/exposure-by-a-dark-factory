import sys
from playwright.sync_api import sync_playwright
URL = sys.argv[1]; OUT = '/w/result/audit/screens/stage-3/'
def vis(page): return page.eval_on_selector_all('[data-testid]', 'els=>els.filter(e=>e.offsetParent!==null).map(e=>[e.dataset.testid,(e.innerText||"").slice(0,70)])')
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in (('phone', 375, 812), ('desk', 1280, 900)):
        page = b.new_context(viewport={'width': w, 'height': h}).new_page()
        errs = []; page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        page.goto(URL + '/dashboard'); page.wait_for_timeout(500)
        page.screenshot(path=OUT + f'{name}-01-before-open.png', full_page=True)
        page.fill('[data-testid=dashboard-token]', 'nope'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(600)
        page.screenshot(path=OUT + f'{name}-02-wrong-token.png', full_page=True)
        print(name, 'wrong token ->', [x for t, x in vis(page) if t == 'dashboard-error'])
        page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(1000)
        page.screenshot(path=OUT + f'{name}-03-first-screen.png')
        page.screenshot(path=OUT + f'{name}-04-open-full.png', full_page=True)
        print(name, 'summary', [(t, x.replace('\n', ' ')) for t, x in vis(page) if t.startswith('summary-')])
        print(name, 'act first text:', page.inner_text('body')[:900].replace('\n', ' | '))
        print(name, 'scroll', page.evaluate('[document.documentElement.scrollWidth, innerWidth]'))
        rows = page.eval_on_selector('[data-testid=exposures]', 'e=>[...e.children].length'); print(name, 'rows', rows)
        for eco in ('heron', 'crane', 'wren', 'plain', ''):
            page.select_option('[data-testid=exposures-ecosystem]', eco); page.wait_for_timeout(400)
            print(name, 'filter', repr(eco), page.eval_on_selector('[data-testid=exposures]', 'e=>e.children.length'), page.evaluate('document.documentElement.scrollWidth'))
        page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(600)
        page.screenshot(path=OUT + f'{name}-05-after-refresh.png', full_page=True)
        print(name, 'errors', errs)
    b.close()
