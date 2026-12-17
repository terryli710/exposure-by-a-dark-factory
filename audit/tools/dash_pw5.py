from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in (('phone', 375, 812), ('desk', 1280, 900)):
        page = b.new_context(viewport={'width': w, 'height': h}).new_page()
        page.goto('http://localhost:18401/dashboard'); page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(800)
        t = page.inner_text('body'); import re
        print(name, re.findall(r'(?:Overdue|overdue) \d+ days?', t), 'scroll', page.evaluate('[document.documentElement.scrollWidth, innerWidth]'))
        page.screenshot(path='/w/result/audit/screens/stage-2/%s-11-one-day-late.png' % name)
    b.close()
