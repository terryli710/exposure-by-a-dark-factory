"""§2 limits together: full data volume, 50 in flight, 1 s per request (10 s reset/import), 180 days,
answers checked against the model. Random shape and a shape built against planning/listing work."""
import concurrent.futures as cf
import random
import time

import httpx

from lib import BASE, FEED, OPS, SCAN, Api, Model, ok, vkey

LIMIT = 1.0
R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


class Timed:
    def __init__(self):
        self.worst = {}

    def note(self, kind, dt, extra=""):
        if dt > self.worst.get(kind, (0, ""))[0]:
            self.worst[kind] = (dt, extra)

    def check(self):
        print("slowest answers:", {k: round(v[0], 3) for k, v in self.worst.items()})
        bad = {k: v for k, v in self.worst.items() if v[0] > (10.0 if k in ("reset", "import") else LIMIT)}
        assert not bad, bad


def _client():
    return httpx.Client(base_url=BASE, timeout=20, limits=httpx.Limits(max_connections=60))


def _par_post(c, tm, kind, items, n=16):
    """items: list of (path, token, body). Returns responses in order."""
    def one(it):
        path, tok, body = it
        t0 = time.perf_counter()
        r = c.post(path, json=body, headers={"Authorization": "Bearer " + tok, "Idempotency-Key": "s" + str(id(it)) +
                                             str(random.random())})
        tm.note(kind, time.perf_counter() - t0, path)
        return r
    with cf.ThreadPoolExecutor(n) as ex:
        return list(ex.map(one, items))


def _par_get(c, tm, kind, reqs, n=50):
    def one(q):
        path, tok, params = q
        t0 = time.perf_counter()
        r = c.get(path, params=params, headers={"Authorization": "Bearer " + tok})
        tm.note(kind, time.perf_counter() - t0, str(params))
        assert r.status_code == 200, r.text
        return r
    with cf.ThreadPoolExecutor(n) as ex:
        return list(ex.map(one, reqs))


def full_world(rng, nteam=20, ndep=300):
    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(nteam)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % nteam),
             "criticality": rng.randint(1, 5), "windows": sorted(rng.sample(range(7), rng.randint(1, 3)))}
            for i in range(ndep)]
    return {"teams": teams, "deployments": deps, "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}


def _timed_reset(api, tm, w):
    t0 = time.perf_counter()
    api.reset(w)
    tm.note("reset", time.perf_counter() - t0)


def _reads(c, tm, m, w, day):
    """50 simultaneous requests of each read kind, answers checked."""
    deps = [d["deployment_id"] for d in w["deployments"]]
    tok = {d["deployment_id"]: [t["token"] for t in w["teams"] if t["team_id"] == d["team_id"]][0]
           for d in w["deployments"]}
    _par_get(c, tm, "GET /summary", [("/summary", OPS, None)] * 50)
    rs = _par_get(c, tm, "GET /exposures", [("/exposures", OPS, {"limit": 500})] * 25 +
                  [("/exposures", tok[deps[i]], {"limit": 500}) for i in range(25)])
    exp = m.exposures()
    assert rs[0].json()["exposures"] == exp[:500]
    _par_get(c, tm, "GET /exposures?deployment_id", [("/exposures", OPS, {"deployment_id": deps[i * 6]})
                                                     for i in range(50)])
    _par_get(c, tm, "GET /exposures?after", [("/exposures", OPS, {"limit": 500, "after": deps[i * 6] + "/ADV-300"})
                                             for i in range(50)])
    rs = _par_get(c, tm, "GET /deployments", [("/deployments/" + deps[i * 6], OPS, None) for i in range(50)])
    for i, r in enumerate(rs):
        d = deps[i * 6]
        assert r.json()["deployment"]["packages"] == [{"package": p, "version": v}
                                                      for p, v in sorted(m.runs[d].items())]
    advs = sorted(m.adv)
    if advs:
        _par_get(c, tm, "GET /advisories", [("/advisories/" + advs[i * 7 % len(advs)], OPS, None) for i in range(50)])
    t0 = time.perf_counter()
    r = c.get("/_test/export")
    tm.note("GET /_test/export", time.perf_counter() - t0)
    assert r.status_code == 200
    return r.content


def _check_all(api, m):
    got = api.exposures_all()
    assert got == m.exposures()
    assert api.summary() == m.summary()


def test_full_size_random_180_days(raw_api):
    """§2 data volume and timings with random data over 180 days; §1 rules 3/4 on every plan; §13 import at size."""
    rng = random.Random(7)
    tm = Timed()
    api = raw_api
    w = full_world(rng)
    _timed_reset(api, tm, w)
    m = Model(w)
    c = _client()
    pkgs = ["pkg-%02d" % i for i in range(100)]
    vers = {p: sorted({"%d.%d.%d" % (rng.randint(0, 3), rng.randint(0, 12), rng.randint(0, 20)) for _ in range(40)},
                      key=vkey)[:30] for p in pkgs}
    rel = [("/releases", FEED, {"package": p, "version": v, "day": 0}) for p in pkgs for v in vers[p]][:3000]
    for r in _par_post(c, tm, "POST /releases", rel):
        assert r.status_code == 201, r.text
    for _, _, b in rel:
        m.release(b["package"], b["version"], 0)
    scans = []
    for d in w["deployments"]:
        runs = {p: rng.choice(vers[p][:20]) for p in rng.sample(pkgs, 30)}
        scans.append(("/deployments/%s/scans" % d["deployment_id"], SCAN,
                      {"day": 0, "packages": [{"package": p, "version": v} for p, v in runs.items()]}))
        m.scan(d["deployment_id"], runs, 0)
    for r in _par_post(c, tm, "POST /scans", scans):
        assert r.status_code == 200, r.text
    nadv = 0

    def publish(day, count):
        nonlocal nadv
        items = []
        for _ in range(count):
            p = rng.choice(pkgs)
            vs = vers[p]
            rg = []
            for _ in range(rng.randint(1, 10)):
                i = rng.randrange(len(vs) - 1)
                j = rng.randrange(i + 1, len(vs))
                rg.append(R(rng.choice([vs[i], None]) if rng.random() < 0.2 else vs[i], vs[j]))
            aid = "ADV-%03d" % nadv
            nadv += 1
            items.append(("/advisories", FEED, {"advisory_id": aid, "package": p, "ranges": rg,
                                                 "severity": rng.randint(0, 100), "likelihood": rng.randint(0, 1000),
                                                 "day": day}))
        for r in _par_post(c, tm, "POST /advisories", items):
            assert r.status_code == 201, r.text
        for _, _, b in items:
            m.advisory(b["advisory_id"], b["package"], b["ranges"], b["severity"], day, b["likelihood"])
    publish(0, 400)
    _check_all(api, m)
    _reads(c, tm, m, w, 0)
    for day in range(1, 180):
        if nadv < 600 and day % 2 == 0:
            publish(day, min(3, 600 - nadv))
        if day % 9 == 0 and m.adv:
            aid = rng.choice(sorted(a for a in m.adv if m.adv[a]["exploited_day"] is None))
            ok(api.exploited(aid, day)); m.exploited(aid, day)
        if day % 13 == 0:
            d = rng.choice(w["deployments"])["deployment_id"]
            cr = rng.randint(1, 5)
            ok(api.change(d, day, criticality=cr)); m.change(d, day, criticality=cr)
        slots = 1000 if day % 10 == 0 else rng.randint(5, 60)
        t0 = time.perf_counter()
        r = api.plan(day, slots)
        tm.note("POST /plans", time.perf_counter() - t0, "day %d slots %d" % (day, slots))
        p = ok(r, 201)["plan"]
        bad = m.check_plan(day, slots, p["upgrades"])
        assert not bad, bad[:3]
        by = {}
        for u in p["upgrades"]:
            by.setdefault(u["deployment_id"], []).append(u)
        items = []
        for d, ups in sorted(by.items())[:60]:
            runs = dict(m.runs[d])
            for u in ups:
                runs[u["package"]] = u["version"]
            m.scan(d, runs, day)
            items.append(("/deployments/%s/scans" % d, SCAN,
                          {"day": day, "packages": [{"package": q, "version": v} for q, v in runs.items()]}))
        for r in _par_post(c, tm, "POST /scans", items):
            assert r.status_code == 200, r.text
        if day % 45 == 0:
            _check_all(api, m)
            doc = _reads(c, tm, m, w, day)
    doc = _reads(c, tm, m, w, 179)
    _check_all(api, m)
    t0 = time.perf_counter()
    r = api.call("POST", "/_test/import", None, raw=doc, key=None)
    tm.note("import", time.perf_counter() - t0)
    assert r.status_code == 204
    _check_all(api, m)
    c.close()
    tm.check()


def test_full_size_built_against_method(raw_api):
    """§2 limits with the hardest shape the limits permit: 300 deployments x 30 packages, 600 advisories with 10
    ranges each, all deployments in window, equal weights everywhere (ties), closing versions deep in the release
    list; 180,000 open exposures; risk beyond 2^31 (§1 'all arithmetic is exact')."""
    tm = Timed()
    api = raw_api
    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(20)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % 20), "criticality": 5,
             "windows": list(range(7))} for i in range(300)]
    w = {"teams": teams, "deployments": deps, "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}
    _timed_reset(api, tm, w)
    m = Model(w)
    c = _client()
    pkgs = ["pkg-%02d" % i for i in range(100)]
    vers = ["1.%d.0" % i for i in range(30)]
    rel = [("/releases", FEED, {"package": p, "version": v, "day": 0}) for p in pkgs for v in vers]
    for r in _par_post(c, tm, "POST /releases", rel):
        assert r.status_code == 201, r.text
    for p in pkgs:
        for v in vers:
            m.release(p, v, 0)
    hot = pkgs[:20]
    runs = {p: "1.0.0" for p in pkgs[:30]}
    scans = [("/deployments/%s/scans" % d["deployment_id"], SCAN,
              {"day": 0, "packages": [{"package": p, "version": v} for p, v in runs.items()]}) for d in deps]
    for r in _par_post(c, tm, "POST /scans", scans):
        assert r.status_code == 200, r.text
    for d in deps:
        m.scan(d["deployment_id"], runs, 0)
    items = []
    for k in range(600):
        p = hot[k % 20]
        hole = 28 - (k // 20) % 10       # the only closing versions: 1.<hole>.0 and 1.29.0
        rg = []
        for lo_, hi_ in ((0, hole), (hole + 1, 29)):     # cover 1.0.0 .. 1.28.0 except the hole, 3 at a time
            for a in range(lo_, hi_, 3):
                rg.append(R("1.%d.0" % a, "1.%d.0" % min(a + 3, hi_)))
        items.append(("/advisories", FEED, {"advisory_id": "ADV-%03d" % k, "package": p, "ranges": rg,
                                             "severity": 100, "likelihood": 500, "day": 0}))
    for r in _par_post(c, tm, "POST /advisories", items):
        assert r.status_code == 201, r.text
    for _, _, b in items:
        m.advisory(b["advisory_id"], b["package"], b["ranges"], b["severity"], 0, b["likelihood"])
    expl = [("/advisories/ADV-%03d/exploited" % k, FEED, {"day": 8}) for k in range(600)]
    for r in _par_post(c, tm, "POST /exploited", expl):
        assert r.status_code == 200, r.text
    for k in range(600):
        m.exploited("ADV-%03d" % k, 8)
    assert len(m.open) == 180000
    s = api.summary()
    assert s == m.summary() and s["risk"] > 2 ** 31, s
    _reads(c, tm, m, w, 8)
    for day, slots in ((8, 1000), (9, 1000), (10, 999), (11, 1)):
        t0 = time.perf_counter()
        r = api.plan(day, slots)
        tm.note("POST /plans", time.perf_counter() - t0, "tie shape slots %d" % slots)
        p = ok(r, 201)["plan"]
        bad = m.check_plan(day, slots, p["upgrades"])
        assert not bad, bad[:3]
        assert len(p["upgrades"]) == slots
    got = api.exposures_all()
    assert got == m.exposures()
    t0 = time.perf_counter()
    doc = c.get("/_test/export").content
    tm.note("GET /_test/export", time.perf_counter() - t0)
    t0 = time.perf_counter()
    r = api.call("POST", "/_test/import", None, raw=doc, key=None)
    tm.note("import", time.perf_counter() - t0)
    assert r.status_code == 204
    assert api.summary() == m.summary()
    c.close()
    tm.check()
