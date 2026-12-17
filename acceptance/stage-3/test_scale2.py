"""Stage-2 at the §2 limits (they continue): 100 packages across the four ecosystems, 3,000 releases, 600 advisories
of 10 ranges, 300 deployments x 30 packages, 180 days, 50 requests in flight per read kind (including the new
`ecosystem` filter), 1 s per answer, with yanks and freezes; every plan checked against rules 3 and 4 as changed by
"Plans", answers against the oracle. Then a shape built against slot grouping."""
import random
import time

import versions
from lib import FEED, OPS, SCAN, Model, ok
from test_scale import Timed, _client, _par_get, _par_post, _timed_reset, full_world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
ECOS = ("plain", "wren", "heron", "crane")


def _versions(eco, rng):
    """30 distinct versions of one package, oldest first, in the ecosystem's own spelling."""
    if eco == "plain":
        vs = ["1.%d.%d" % (i, rng.randint(0, 3)) for i in range(30)]
    elif eco == "wren":
        vs = [t % i for i in range(15) for t in ("2.%d.0-alpha.1", "2.%d.0+b" + str(rng.randint(0, 9)))]
    elif eco == "heron":
        vs = [t % i for i in range(15) for t in ("1!1.%drc1", "1!1.%d.0.0.0")]
    else:
        vs = [t % i for i in range(15) for t in ("1:%d.0~rc1-1", "1:%d.0+dfsg-1")]
    vs.sort(key=lambda v: versions.key(eco, v))
    assert all(versions.key(eco, a) < versions.key(eco, b) for a, b in zip(vs, vs[1:])), vs
    return vs


def _pk(e, n):
    return n if e == "plain" else (e, n)


def _entry(pk, v):
    if isinstance(pk, tuple):
        return {"ecosystem": pk[0], "package": pk[1], "version": v}
    return {"package": pk, "version": v}


def _reads(c, tm, m, w):
    deps = [d["deployment_id"] for d in w["deployments"]]
    tok = {d["deployment_id"]: [t["token"] for t in w["teams"] if t["team_id"] == d["team_id"]][0]
           for d in w["deployments"]}
    s = _par_get(c, tm, "GET /summary", [("/summary", OPS, None)] * 50)
    assert s[0].json() == m.summary()
    rs = _par_get(c, tm, "GET /exposures", [("/exposures", OPS, {"limit": 500})] * 25 +
                  [("/exposures", tok[deps[i]], {"limit": 500}) for i in range(25)])
    assert rs[0].json()["exposures"] == m.exposures()[:500]
    rs = _par_get(c, tm, "GET /exposures?ecosystem", [("/exposures", OPS, {"limit": 500, "ecosystem": ECOS[i % 4]})
                                                      for i in range(50)])
    for i in range(4):
        assert rs[i].json()["exposures"] == m.exposures(ecosystem=ECOS[i])[:500], ECOS[i]
    _par_get(c, tm, "GET /exposures?after", [("/exposures", OPS, {"limit": 500, "after": deps[i * 6] + "/ADV-300",
                                                                  "ecosystem": ECOS[i % 4]}) for i in range(50)])
    rs = _par_get(c, tm, "GET /deployments", [("/deployments/" + deps[i * 6], OPS, None) for i in range(50)])
    for i, r in enumerate(rs):
        assert r.json()["deployment"]["packages"] == m.packages_record(deps[i * 6])


def _plan(api, tm, m, day, slots, what):
    t0 = time.perf_counter()
    r = api.plan(day, slots)
    tm.note("POST /plans", time.perf_counter() - t0, "%s day %d slots %d" % (what, day, slots))
    p = ok(r, 201)["plan"]
    bad = m.check_plan(day, slots, p["upgrades"])
    assert not bad, bad[:3]
    return p["upgrades"]


def test_full_size_ecosystems_180_days(raw_api):
    rng = random.Random(23)
    tm = Timed()
    api = raw_api
    w = full_world(rng)
    _timed_reset(api, tm, w)
    m = Model(w)
    c = _client()
    pkgs = [_pk(ECOS[i % 4], "pkg-%02d" % i) for i in range(100)]
    vers = {pk: _versions(pk[0] if isinstance(pk, tuple) else "plain", rng) for pk in pkgs}
    rel = []
    for pk in pkgs:
        for v in vers[pk]:
            b = _entry(pk, v)
            b["day"] = 0
            rel.append(("/releases", FEED, b))
    for r in _par_post(c, tm, "POST /releases", rel):
        assert r.status_code == 201, r.text
    for pk in pkgs:
        for v in vers[pk]:
            m.release(pk, v, 0)
    scans = []
    for d in w["deployments"]:
        runs = {pk: rng.choice(vers[pk][:20]) for pk in rng.sample(pkgs, 30)}
        scans.append(("/deployments/%s/scans" % d["deployment_id"], SCAN,
                      {"day": 0, "packages": [_entry(pk, v) for pk, v in runs.items()]}))
        m.scan(d["deployment_id"], runs, 0)
    for r in _par_post(c, tm, "POST /scans", scans):
        assert r.status_code == 200, r.text
    items = []
    for k in range(600):
        pk = pkgs[k % 100]
        vs = vers[pk]
        rg = []
        for _ in range(10):
            i = rng.randrange(len(vs) - 1)
            j = rng.randrange(i + 1, len(vs))
            rg.append(R(vs[i] if rng.random() < 0.8 else None, vs[j]))
        b = _entry(pk, None)
        del b["version"]
        b.update({"advisory_id": "ADV-%03d" % k, "ranges": rg, "severity": rng.randint(0, 100),
                  "likelihood": rng.randint(0, 1000), "day": 0})
        items.append(("/advisories", FEED, b))
    for r in _par_post(c, tm, "POST /advisories", items):
        assert r.status_code == 201, r.text
    for (_, _, b), k in zip(items, range(600)):
        m.advisory(b["advisory_id"], pkgs[k % 100], b["ranges"], b["severity"], 0, b["likelihood"])
    _reads(c, tm, m, w)
    for day in range(1, 180):
        if day % 3 == 0:
            pk = rng.choice(pkgs)
            left = sorted(m.allowed_targets(pk))
            if left:
                v = rng.choice(left)
                b = _entry(pk, v)
                b["day"] = day
                ok(api.post("/yanks", FEED, b), 200)
                m.yank(pk, v, day)
        if day % 2 == 0:
            d = rng.choice(w["deployments"])["deployment_id"]
            f, u = day + rng.randint(0, 2), day + rng.randint(3, 9)
            ok(api.freeze(d, f, u, day), 201)
            m.freeze(d, f, u, day)
        if day % 11 == 0:
            aid = rng.choice(sorted(a for a in m.adv if m.adv[a]["exploited_day"] is None))
            ok(api.exploited(aid, day))
            m.exploited(aid, day)
        slots = 1000 if day % 30 == 0 else rng.randint(1, 60)
        ups = _plan(api, tm, m, day, slots, "random")
        by = {}
        for u in ups:
            by.setdefault(u["deployment_id"], []).append(u)
        items = []
        for d, us in sorted(by.items())[:25]:
            runs = dict(m.runs[d])
            for u in us:
                runs[_pk(u["ecosystem"], u["package"])] = u["version"]
            m.scan(d, runs, day)
            items.append(("/deployments/%s/scans" % d, SCAN,
                          {"day": day, "packages": [_entry(pk, v) for pk, v in runs.items()]}))
        for r in _par_post(c, tm, "POST /scans", items):
            assert r.status_code == 200, r.text
        if day % 60 == 0:
            _reads(c, tm, m, w)
    _reads(c, tm, m, w)
    assert api.exposures_all() == m.exposures()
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


def test_full_size_built_against_slot_grouping(raw_api):
    """Every exposure closable by many versions of one heron or wren package, deployments at ten different versions,
    equal weights: the plan must choose among many slot groupings that look equally good; 1, 7, 50 and 1,000 slots;
    answers checked by the rules and timed."""
    tm = Timed()
    api = raw_api
    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(20)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % 20), "criticality": 5,
             "windows": list(range(7))} for i in range(300)]
    w = {"teams": teams, "deployments": deps, "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}
    _timed_reset(api, tm, w)
    m = Model(w)
    c = _client()
    pkgs = [("heron" if i % 2 else "wren", "pkg-%02d" % i) for i in range(100)]
    vs = {"heron": ["1.%d" % i for i in range(30)], "wren": ["1.%d.0" % i for i in range(30)]}
    rel = [("/releases", FEED, {"ecosystem": e, "package": n, "version": v, "day": 0}) for e, n in pkgs for v in vs[e]]
    for r in _par_post(c, tm, "POST /releases", rel):
        assert r.status_code == 201, r.text
    for e, n in pkgs:
        for v in vs[e]:
            m.release((e, n), v, 0)
    hot = pkgs[:30]
    scans = []
    for i, d in enumerate(deps):
        runs = {pk: vs[pk[0]][i % 10] for pk in hot}
        scans.append(("/deployments/%s/scans" % d["deployment_id"], SCAN,
                      {"day": 0, "packages": [_entry(pk, v) for pk, v in runs.items()]}))
        m.scan(d["deployment_id"], runs, 0)
    for r in _par_post(c, tm, "POST /scans", scans):
        assert r.status_code == 200, r.text
    items = []
    for k in range(600):
        e, n = hot[k % 30]
        lo = (k // 30) % 10                      # versions 1.0 .. 1.(lo+9) exposed; 1.(lo+10) .. 1.29 close it
        rg = [R(vs[e][a], vs[e][min(a + 1, lo + 10)]) for a in range(lo, lo + 10)]
        rg[0] = R(None, rg[0]["fixed"])
        items.append(("/advisories", FEED, {"advisory_id": "ADV-%03d" % k, "ecosystem": e, "package": n, "ranges": rg,
                                             "severity": 100, "likelihood": 500, "day": 0}))
    for r in _par_post(c, tm, "POST /advisories", items):
        assert r.status_code == 201, r.text
    for _, _, b in items:
        m.advisory(b["advisory_id"], (b["ecosystem"], b["package"]), b["ranges"], 100, 0, 500)
    assert len(m.open) > 50000
    _reads(c, tm, m, w)
    for day, slots in ((1, 1), (2, 7), (3, 50), (4, 1000)):
        _plan(api, tm, m, day, slots, "grouping shape")
    c.close()
    tm.check()
