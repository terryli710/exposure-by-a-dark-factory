"""Stage-2 "Dashboard", in Chromium at phone (375 px) and desktop (1280 px) width. Runs in the df-harness-runner
image (Playwright) sharing the service container's network; BASE_URL is the service as the browser sees it.
Every expected value comes from the service's own GET /summary and GET /exposures at the same moment, which the
HTTP tests check against the oracle. Screenshots go to $SHOTS for the reading by hand."""
import os
import re
import time
from urllib.parse import urlsplit

import pytest

from lib import BASE, FEED, OPS, SCAN, T1, Api, ok, world

pw = pytest.importorskip("playwright.sync_api")

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
SHOTS = os.environ.get("SHOTS", "")
BIG = 2 ** 64 + 5          # Q8(c): "numbers are exact decimals for any size"
ECOS = ["plain", "wren", "heron", "crane"]
WIDTHS = {"phone": (375, 740), "desktop": (1280, 900)}
WAIT = 15.0
ORIGIN = urlsplit(BASE)
SAME_HOSTS = {"%s:%s" % (h, ORIGIN.port) for h in ("127.0.0.1", "localhost", ORIGIN.hostname)}

VIS_JS = """() => Array.from(document.querySelectorAll('[data-testid^="summary-"],[data-testid^="exposure-"]'))
  .filter(e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
                 return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; })
  .map(e => e.getAttribute('data-testid'))"""
ROWS_JS = """() => { const c = document.querySelector('[data-testid="exposures"]');
  return c ? Array.from(c.children).map(e => e.getAttribute('data-testid')) : null; }"""
TEXTS_JS = """(ids) => ids.map(t => { const e = document.querySelector('[data-testid="' + t + '"]');
  if (!e) return null; const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  return [e.innerText, r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none']; })"""


def _fill_fleet(api):
    """60 deployments x 4 ecosystems = 240 open exposures: exploited, overdue and open rows; days beyond 2^64."""
    deps = [{"deployment_id": "d%02d" % i, "team_id": "t1", "criticality": 1 + i % 5, "windows": [0, 1]}
            for i in range(60)]
    api.reset(world(deps=deps))
    fixed = {"plain": "2.0.0", "wren": "2.0.0", "heron": "2.0", "crane": "2.0"}
    old = {"plain": "1.0.0", "wren": "1.0.0-rc.1", "heron": "1.0", "crane": "0.9~rc1-1"}
    for e in ECOS:
        ok(api.release("libz", old[e], 0, eco=e), 201)
        ok(api.release("libz", fixed[e], 0, eco=e), 201)
    sev = {"plain": 70, "wren": 20, "heron": 95, "crane": 50}
    for e in ECOS:
        ok(api.advisory("A-" + e, "libz", [R(None, fixed[e])], sev[e], 0, eco=e), 201)
    runs = {(e, "libz") if e != "plain" else "libz": old[e] for e in ECOS}
    for i in range(0, 60, 2):          # even: opened on day 1, overdue at the end; odd: opened on day BIG, open
        ok(api.scan("d%02d" % i, runs, 1))
    ok(api.exploited("A-wren", 2))
    for i in range(1, 60, 2):
        ok(api.scan("d%02d" % i, runs, BIG))
    s = api.summary()
    assert s["open_exposures"] == 240 and s["overdue"] > 0 and s["exploited_open"] == 60
    return s


def _expected_rows(api, eco=""):
    p = {"limit": 50}
    if eco:
        p["ecosystem"] = eco
    return ok(api.get("/exposures", OPS, params=p))["exposures"]


def _state(e):
    return "exploited" if e["exploited"] else "overdue" if e["overdue"] else "open"


def _norm(t):
    return " ".join((t or "").split())


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        yield b
        b.close()


class Page:
    """One page with every request it makes recorded; requests to other hosts are refused and remembered."""

    def __init__(self, browser, width):
        w, h = WIDTHS[width]
        self.width = width
        self.ctx = browser.new_context(viewport={"width": w, "height": h})
        self.foreign = []
        self.ctx.route("**/*", self._route)
        self.p = self.ctx.new_page()
        self.p.set_default_timeout(WAIT * 1000)
        r = self.p.goto(BASE + "/dashboard", wait_until="load")
        assert r is not None and r.status == 200, "GET /dashboard in the browser"

    def _route(self, route):
        u = urlsplit(route.request.url)
        if u.scheme in ("data", "blob", "about") or u.netloc in SAME_HOSTS:
            route.continue_()
        else:
            self.foreign.append(route.request.url)
            route.abort()

    def close(self):
        self.ctx.close()

    def tid(self, t):
        return self.p.locator('[data-testid="%s"]' % t)

    def visible_fleet(self):
        return self.p.evaluate(VIS_JS)

    def open(self, token):
        self.tid("dashboard-token").fill(token)
        self.tid("dashboard-open").click()

    def texts(self, ids):
        """[(normalised text, visible)] or None per data-testid, read in one go."""
        return [None if x is None else (_norm(x[0]), x[1]) for x in self.p.evaluate(TEXTS_JS, ids)]

    def wait(self, cond, what):
        t0 = time.time()
        last = None
        while time.time() - t0 < WAIT:
            try:
                last = cond()
                if last is True or (last and not isinstance(last, str)):
                    return last
            except pw.Error as e:          # element not there yet
                last = str(e)[:200]
            time.sleep(0.15)
        raise AssertionError("%s: not reached within %.0f s (last: %r)" % (what, WAIT, last))

    def shot(self, name):
        if SHOTS:
            self.p.screenshot(path=os.path.join(SHOTS, "%s-%s.png" % (name, self.width)), full_page=True)

    def error_visible(self):
        loc = self.tid("dashboard-error")
        return loc.count() > 0 and loc.first.is_visible() and _norm(loc.first.inner_text()) != ""

    def error_hidden(self):
        loc = self.tid("dashboard-error")
        return loc.count() == 0 or not loc.first.is_visible()

    def rows_match(self, api, eco=""):
        """`exposures` holds exactly the first 50 rows of GET /exposures in the chosen ecosystem, in order, each with
        package, version, due and state as the specification writes them. Returns True or a reason."""
        exp = _expected_rows(api, eco)
        ids = self.p.evaluate(ROWS_JS)
        want = ["exposure-%s/%s" % (e["deployment_id"], e["advisory_id"]) for e in exp]
        if ids != want:
            return "rows %s... expected %s..." % ((ids or [])[:3], want[:3])
        ask, exp_t = [], []
        for e, base in zip(exp, want):
            ask += [base, base + "-package", base + "-version", base + "-due", base + "-state"]
            exp_t += [None, "%s %s" % (e["ecosystem"], e["package"]), e["version"], str(e["fix_by"]), _state(e)]
        for t, got, x in zip(ask, self.texts(ask), exp_t):
            if got is None:
                return t + " missing"
            if not got[1]:
                return t + " not visible"
            if x is not None and got[0] != x:
                return "%s shows %r, expected %r" % (t, got[0], x)
        return True

    def summary_matches(self, s):
        fs = ("day", "open_exposures", "overdue", "exploited_open", "risk")
        ids = ["summary-" + f.replace("_", "-") for f in fs]
        for t, f, got in zip(ids, fs, self.texts(ids)):
            if got is None or not got[1]:
                return t + " missing or hidden"
            if got[0] != str(s[f]):
                return "%s shows %r, expected %s" % (t, got[0], s[f])
        return True


@pytest.fixture
def api():
    a = Api()
    yield a
    a.close()


def test_dashboard_needs_no_token(api):
    """"GET /dashboard serves a page for the operations team and needs no token.\""""
    api.reset(world())
    r = api.get("/dashboard")
    assert r.status_code == 200 and "text/html" in r.headers.get("content-type", ""), (r.status_code, r.headers)


def _fits(pg, width, testids):
    """Dispatch, Q11: "no horizontal page scrolling at 375 px, all controls inside the viewport"."""
    over = pg.p.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    assert over[0] <= over[1] + 1, "page scrolls sideways at %s width: %s" % (width, over)
    for t in testids:
        box = pg.tid(t).first.bounding_box()
        assert box and box["x"] >= -1 and box["x"] + box["width"] <= WIDTHS[width][0] + 1, (t, box)


@pytest.mark.parametrize("width", list(WIDTHS))
def test_open_shows_fleet(browser, api, width):
    """"dashboard-open ... Reads the fleet with the token in dashboard-token and shows it"; the five summary fields
    "each as a plain decimal integer"; "exposures ... Its children are the exposure rows: the first 50 exposures of
    GET /exposures in the chosen ecosystem, in that order"; package "as heron libz"; version; due "as a plain decimal
    integer"; state exploited / overdue / open. "Before dashboard-open succeeds, no summary-* or exposure-* element
    is visible." "loads nothing from any other host." Dispatch: "clear in every state, at phone and desktop width"
    (no sideways scrolling of the page)."""
    s = _fill_fleet(api)
    pg = Page(browser, width)
    try:
        assert pg.visible_fleet() == [], "fleet elements visible before open"
        assert pg.error_hidden(), "dashboard-error visible before any open"
        pg.shot("1-before-open")
        _fits(pg, width, ("dashboard-token", "dashboard-open"))
        pg.open(OPS)
        pg.wait(lambda: pg.summary_matches(s), "summary after open")
        pg.wait(lambda: pg.rows_match(api), "rows after open")
        assert pg.error_hidden()
        opts = pg.tid("exposures-ecosystem").first.evaluate("e => [e.tagName, Array.from(e.options).map(o => o.value)]")
        assert opts[0] == "SELECT" and len(opts[1]) == 5 and set(opts[1]) == {""} | set(ECOS), opts
        assert pg.tid("exposures-ecosystem").first.input_value() == ""
        pg.shot("2-open")
        _fits(pg, width, ("dashboard-token", "dashboard-open", "dashboard-refresh", "exposures-ecosystem",
                          "summary-risk"))
        assert pg.foreign == [], "requests to other hosts: %s" % pg.foreign[:5]
    finally:
        pg.close()


@pytest.mark.parametrize("width", list(WIDTHS))
def test_wrong_tokens_show_error_and_nothing_else(browser, api, width):
    """"dashboard-error: Visible, with a message, when the token is not the ops token. No part of the fleet is shown
    with it." Q8(a): only the ops token opens it; a failed open hides any earlier fleet."""
    _fill_fleet(api)
    pg = Page(browser, width)
    try:
        for tok in ("nope-tok", FEED, SCAN, T1, ""):
            pg.open(tok)
            pg.wait(pg.error_visible, "dashboard-error for token %r" % tok)
            assert pg.visible_fleet() == [], "fleet shown with token %r: %s" % (tok, pg.visible_fleet()[:5])
        pg.shot("3-error")
        _fits(pg, width, ("dashboard-token", "dashboard-open"))
        pg.open(OPS)
        pg.wait(lambda: pg.summary_matches(api.summary()), "summary after open with ops token")
        pg.wait(pg.error_hidden, "dashboard-error hidden after a successful open")
        assert pg.tid("exposures-ecosystem").first.input_value() == "", "filter not at all ecosystems after open"
        _fits(pg, width, ("dashboard-token", "dashboard-open", "exposures-ecosystem", "summary-risk"))
        pg.open("bad-tok")
        pg.wait(pg.error_visible, "dashboard-error after a success")
        pg.wait(lambda: pg.visible_fleet() == [], "earlier fleet hidden after a failed open")
        assert pg.foreign == []
    finally:
        pg.close()


@pytest.mark.parametrize("width", list(WIDTHS))
def test_ecosystem_filter_and_refresh(browser, api, width):
    """"exposures-ecosystem ... Choosing one shows the matching exposures"; "dashboard-refresh: Reads the fleet again,
    keeping the token and the ecosystem filter." (Q8(d))"""
    s = _fill_fleet(api)
    pg = Page(browser, width)
    try:
        pg.open(OPS)
        pg.wait(lambda: pg.rows_match(api), "rows after open")
        for eco in ECOS + [""]:
            pg.tid("exposures-ecosystem").first.select_option(eco)
            pg.wait(lambda: pg.rows_match(api, eco), "rows for ecosystem %r" % eco)
            assert pg.summary_matches(s) is True
        pg.tid("exposures-ecosystem").first.select_option("heron")
        pg.wait(lambda: pg.rows_match(api, "heron"), "heron rows")
        pg.shot("4-heron")
        # the fleet changes: heron libz fixed on d00..d09, a new day, a new exploited advisory
        runs = {"libz": "1.0.0", ("wren", "libz"): "1.0.0-rc.1", ("heron", "libz"): "2.0",
                ("crane", "libz"): "0.9~rc1-1"}
        for i in range(10):
            ok(api.scan("d%02d" % i, runs, BIG + 3))
        ok(api.exploited("A-crane", BIG + 4))
        s2 = api.summary()
        assert s2 != s
        pg.tid("dashboard-refresh").first.click()
        pg.wait(lambda: pg.summary_matches(s2), "summary after refresh")
        pg.wait(lambda: pg.rows_match(api, "heron"), "heron rows after refresh")
        assert pg.tid("dashboard-token").first.input_value() == OPS
        assert pg.tid("exposures-ecosystem").first.input_value() == "heron"
        pg.tid("exposures-ecosystem").first.select_option("crane")
        pg.wait(lambda: pg.rows_match(api, "crane"), "crane rows after refresh (all exploited now)")
        pg.shot("5-refresh-crane")
        assert pg.foreign == []
    finally:
        pg.close()


def test_empty_fleet_then_odd_ids(browser, api):
    """A fleet with no exposures: summary of zeros and an empty `exposures` container (rows are only exposures).
    Then ids with '.', ':', '_' and '-' and versions with '~', '+', '!' and ':' shown as written ("exposure-{deployment_id}/
    {advisory_id}", "-version: The exposure's version")."""
    deps = [{"deployment_id": "dep.1:a_b-c", "team_id": "t1", "criticality": 2, "windows": [0]}]
    api.reset(world(deps=deps))
    pg = Page(browser, "phone")
    try:
        pg.open(OPS)
        pg.wait(lambda: pg.summary_matches(api.summary()), "summary of an empty fleet")
        assert pg.p.evaluate(ROWS_JS) == []
        pg.shot("6-empty")
        ok(api.release("libz", "2:0.9~rc1+x-1", 0, eco="crane"))
        ok(api.release("libz", "1!0.3", 0, eco="heron"))
        ok(api.scan("dep.1:a_b-c", {("crane", "libz"): "2:0.9~rc1+x-1", ("heron", "libz"): "1!0.3"}, 0))
        ok(api.advisory("CVE-1.2:3_x", "libz", [R(None, None)], 50, 0, eco="crane"))
        ok(api.advisory("GHSA:9.z_y-1", "libz", [R(None, None)], 50, 0, eco="heron"))
        pg.tid("dashboard-refresh").first.click()
        pg.wait(lambda: pg.rows_match(api), "rows with odd ids after refresh")
    finally:
        pg.close()


def test_static_page_names_no_other_host(api):
    """"It is served by the service itself and loads nothing from any other host." Nothing in the page refers to
    another host through src=, @import or url(...)."""
    api.reset(world())
    html = api.get("/dashboard").text
    refs = re.findall(r"""src\s*=\s*["']?\s*((?:https?:)?//[^"'\s>]+)""", html, re.I)
    refs += re.findall(r"""@import\s+(?:url\()?\s*["']?((?:https?:)?//[^"')\s]+)""", html, re.I)
    refs += re.findall(r"""url\(\s*["']?((?:https?:)?//[^"')\s]+)""", html, re.I)
    assert not [u for u in refs if urlsplit(u if "//" not in u[:2] else "http:" + u).netloc not in SAME_HOSTS], refs


@pytest.mark.parametrize("width", ["desktop"])
def test_accepted_and_amended_rows(browser, api, width):
    """Stage 4 adds no dashboard rule, the stage-2 ones hold on stage-4 data: "-due" is fix_by (after an amendment of
    severity it is the new one) and "-state" is exploited / overdue / open as the record says, so an accepted exposure
    past its fix_by shows open (its record is not overdue, "Accepted risk")."""
    from lib4 import accept, amend
    _fill_fleet(api)
    ok(amend(api, "A-heron", BIG, severity=10))
    for i in range(0, 20, 2):
        ok(accept(api, "d%02d" % i, "A-plain", BIG + 3, BIG), 201)
    rows = _expected_rows(api)
    acc = [e for e in rows if e["accepted_until"] is not None]
    assert acc and all(not e["overdue"] for e in acc)
    s = api.summary()
    pg = Page(browser, width)
    try:
        pg.open(OPS)
        pg.wait(lambda: pg.summary_matches(s), "summary after open")
        pg.wait(lambda: pg.rows_match(api), "rows after open (accepted and amended)")
        pg.shot("6-accepted")
    finally:
        pg.close()
