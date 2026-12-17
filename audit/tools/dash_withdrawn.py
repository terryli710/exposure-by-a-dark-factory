from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); page = b.new_page(viewport={'width':1280,'height':900}); page.goto('http://172.17.0.2:8080/dashboard')
    page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(3000)
    t = page.inner_text('body'); print('after open:', [l for l in t.split('\n') if 'open in' in l or 'withdrawn' in l])
    page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(2500)
    t = page.inner_text('body'); print('after refresh:', [l for l in t.split('\n') if 'open in' in l or 'withdrawn' in l])
    page.select_option('[data-testid=exposures-ecosystem]', 'crane'); page.wait_for_timeout(1500)
    t = page.inner_text('body'); print('crane:', [l for l in t.split('\n') if ' open in' in l or 'withdrawn' in l])
    b.close()
