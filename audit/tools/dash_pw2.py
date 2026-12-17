import sys, json, time, re
from playwright.sync_api import sync_playwright
URL = 'http://localhost:18400'
TEAM = 'tok-pay'
OUT = '/w/result/audit/screens/stage-2/'
log = []
def L(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); log.append(s)
def ids(page):
    return page.eval_on_selector_all('[data-testid]', 'els=>els.map(e=>[e.dataset.testid, e.offsetParent!==null || getComputedStyle(e).position==="fixed", (e.innerText||"").slice(0,60)])')
def visible_fleet(page):
    return [t for t, v, _ in ids(page) if v and (t.startswith('summary-') or t.startswith('exposure-') or t == 'exposures') and t != 'exposures']
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in (('phone', 375, 812), ('desk', 1280, 900)):
        ctx = b.new_context(viewport={'width': w, 'height': h}); page = ctx.new_page()
        hosts = set(); errs = []
        page.on('request', lambda r: hosts.add(re.sub(r'^(\w+://[^/]+).*', r'\1', r.url)))
        page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        page.goto(URL + '/dashboard'); page.wait_for_timeout(500)
        page.screenshot(path=OUT + f'{name}-01-before-open.png', full_page=True)
        L(name, 'before open: visible fleet elements', visible_fleet(page), 'error visible', [t for t, v, _ in ids(page) if t == 'dashboard-error' and v])
        def sw(): return page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        L(name, 'scrollWidth/innerWidth', sw())
        # controls inside viewport
        for tid in ('dashboard-token', 'dashboard-open', 'dashboard-refresh', 'exposures-ecosystem'):
            bb = page.locator(f'[data-testid={tid}]').bounding_box()
            L(name, tid, bb and {k: round(v) for k, v in bb.items()}, 'inside' if bb and bb['x'] >= 0 and bb['x'] + bb['width'] <= w else 'OUTSIDE')
        # empty token
        page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(500)
        L(name, 'empty token: error', [t for t, v, x in ids(page) if t == 'dashboard-error' and v], 'fleet', visible_fleet(page))
        page.screenshot(path=OUT + f'{name}-02-empty-token.png', full_page=True)
        for tn, tok in (('unknown', 'zzz'), ('team', TEAM), ('feed', 'feed-demo'), ('scanner', 'scan-demo')):
            page.fill('[data-testid=dashboard-token]', tok); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(500)
            e = [x for t, v, x in ids(page) if t == 'dashboard-error' and v]
            L(name, 'token', tn, 'error:', e, 'fleet', visible_fleet(page))
            if tn == 'team': page.screenshot(path=OUT + f'{name}-03-wrong-token-team.png', full_page=True)
        # success via Enter key
        page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.press('[data-testid=dashboard-token]', 'Enter'); page.wait_for_timeout(800)
        L(name, 'Enter key opens:', len(visible_fleet(page)) > 0)
        if len(visible_fleet(page)) == 0: page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(800)
        page.screenshot(path=OUT + f'{name}-04-open.png')
        page.screenshot(path=OUT + f'{name}-04-open-full.png', full_page=True)
        L(name, 'summary', {t: x for t, v, x in ids(page) if t.startswith('summary-') and v}, 'scroll', sw(), 'error visible', [1 for t, v, x in ids(page) if t == 'dashboard-error' and v])
        rows = page.eval_on_selector('[data-testid=exposures]', 'e=>[...e.children].map(c=>c.dataset.testid)')
        L(name, 'rows', len(rows), rows[:2])
        r0 = rows[0]
        for suf in ('-package', '-version', '-due', '-state'):
            L(name, r0 + suf, repr(page.locator(f'[data-testid="{r0}{suf}"]').inner_text()))
        L(name, 'states', page.eval_on_selector_all('[data-testid$="-state"]', 'es=>[...new Set(es.map(e=>e.innerText))]'))
        L(name, 'options', page.eval_on_selector('[data-testid=exposures-ecosystem]', 'e=>[[...e.options].map(o=>[o.value,o.text]), e.value]'))
        for eco in ('heron', 'crane', 'wren', 'plain', ''):
            page.select_option('[data-testid=exposures-ecosystem]', eco); page.wait_for_timeout(500)
            rs = page.eval_on_selector('[data-testid=exposures]', 'e=>[...e.children].map(c=>c.dataset.testid+" "+c.querySelector("[data-testid$=-package]").innerText)')
            L(name, 'filter', repr(eco), len(rs), rs[:2], 'scroll', sw())
            if eco == 'heron': page.screenshot(path=OUT + f'{name}-05-filter-heron.png')
        # refresh
        page.select_option('[data-testid=exposures-ecosystem]', 'wren'); page.wait_for_timeout(400)
        page.fill('[data-testid=dashboard-token]', 'junk')
        page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(600)
        rs = page.eval_on_selector('[data-testid=exposures]', 'e=>[...e.children].length')
        L(name, 'refresh with token field changed to junk: rows', rs, 'error', [1 for t, v, x in ids(page) if t == 'dashboard-error' and v], 'filter', page.eval_on_selector('[data-testid=exposures-ecosystem]', 'e=>e.value'))
        # failed open after success
        page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(600)
        L(name, 'failed open after success: fleet', visible_fleet(page), 'error', [x for t, v, x in ids(page) if t == 'dashboard-error' and v])
        page.screenshot(path=OUT + f'{name}-06-failed-after-success.png', full_page=True)
        # API unreachable
        page.fill('[data-testid=dashboard-token]', 'ops-demo'); page.click('[data-testid=dashboard-open]'); page.wait_for_timeout(600)
        page.route('**/summary*', lambda r: r.abort()); page.route('**/exposures*', lambda r: r.abort())
        page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(800)
        L(name, 'unreachable: error', [x for t, v, x in ids(page) if t == 'dashboard-error' and v], 'fleet', len(visible_fleet(page)))
        page.screenshot(path=OUT + f'{name}-07-unreachable.png', full_page=True)
        page.unroute('**/summary*'); page.unroute('**/exposures*')
        # slow loading
        def slow(r): time.sleep(1.5); r.continue_()
        page.route('**/exposures*', slow)
        page.click('[data-testid=dashboard-refresh]'); page.wait_for_timeout(500)
        page.screenshot(path=OUT + f'{name}-08-loading.png', full_page=True)
        L(name, 'loading: page text', repr(page.inner_text('body')[:300]))
        page.wait_for_timeout(2000); page.unroute('**/exposures*')
        L(name, 'external hosts', hosts, 'console errors', errs[:5])
        ctx.close()
    b.close()
