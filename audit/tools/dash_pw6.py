from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in (('phone', 375, 812), ('desk', 1280, 900)):
        page = b.new_context(viewport={'width': w, 'height': h}).new_page()
        page.goto('http://localhost:18401/dashboard'); page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(800)
        page.select_option('[data-testid=exposures-ecosystem]', 'plain'); page.wait_for_timeout(500)
        page.route('**/summary*', lambda r: r.abort()); page.route('**/exposures*', lambda r: r.abort())
        page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(600)
        vis = lambda: page.eval_on_selector_all('[data-testid^=summary-],[data-testid^=exposure-]', 'es=>es.filter(e=>e.offsetParent!==null).length')
        print(name, 'down: visible fleet els', vis(), 'dashboard-error', page.locator('[data-testid=dashboard-error]').is_visible(), 'problem', page.inner_text('#problem') if page.locator('#problem').count() else None)
        page.unroute('**/summary*'); page.unroute('**/exposures*')
        page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(800)
        print(name, 'back: visible fleet els', vis(), 'filter', page.eval_on_selector('[data-testid=exposures-ecosystem]', 'e=>e.value'), 'problem visible', page.locator('#problem').is_visible(), 'scroll', page.evaluate('[document.documentElement.scrollWidth, innerWidth]'))
    b.close()
