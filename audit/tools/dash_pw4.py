from playwright.sync_api import sync_playwright
OUT = '/w/result/audit/screens/stage-2/'
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={'width': 1280, 'height': 900}); page = ctx.new_page()
    reqs = []; page.on('request', lambda r: reqs.append((r.url, r.headers.get('authorization'))))
    page.goto('http://localhost:18400/dashboard'); src = page.content()
    page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(1000)
    print('summary', page.eval_on_selector_all('[data-testid^=summary-]', 'es=>es.map(e=>e.dataset.testid+"="+e.innerText)'))
    rows = page.eval_on_selector('[data-testid=exposures]', 'e=>[...e.children].map(c=>c.dataset.testid)')
    for r in rows:
        print(r, [page.locator('[data-testid="%s%s"]' % (r, s)).inner_text() for s in ('-package', '-version', '-due', '-state')])
    print('url', page.url, 'cookies', ctx.cookies(), 'storage', page.evaluate('[JSON.stringify(localStorage), JSON.stringify(sessionStorage)]'))
    print('ops-demo in initial source:', 'ops-demo' in src, 'requests', [(u, a) for u, a in reqs])
    print('document text has token:', 'ops-demo' in page.inner_text('body'))
    page.screenshot(path=OUT + 'desk-10-bigints-odd-ids.png')
    b.close()
