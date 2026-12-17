"""Stage 3 at the §2 limits (they continue): 3,000 releases each with up to 10 requirements, 600 advisories of 10
ranges, 300 deployments x 30 packages, a quarter of 180 days with a plan each day, 50 requests in flight per read kind
with as_of on past days, 1 s per answer; answers (via and history included) against the oracle, plans against rule 3.
Then a shape built against via: every deployment runs one dense chain in which each package requires the next ten, so
the number of paths from the top grows exponentially while the reachable set stays small."""
import random
import time

import versions
from lib import FEED, OPS, SCAN, Model, ok
from test_scale import Timed, _client, _par_get, _par_post, _timed_reset, full_world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
ECOS = ("plain", "wren", "heron", "crane")


def _vers(eco):
    if eco == "plain":
        vs = ["1.%d.0" % i for i in range(30)]
    elif eco == "wren":
        vs = ["2.%d.0" % i for i in range(30)]
    elif eco == "heron":
        vs = ["1.%d" % i for i in range(30)]
    else:
        vs = ["1:%d.0-1" % i for i in range(30)]
    assert all(versions.key(eco, a) < versions.key(eco, b) for a, b in zip(vs, vs[1:]))
    return vs


def _pk(e, n):
    return n if e == "plain" else (e, n)


def _entry(pk, v):
    if isinstance(pk, tuple):
        return {"ecosystem": pk[0], "package": pk[1], "version": v}
    return {"package": pk, "version": v}


def _reads_as_of(c, tm, m, w, days):
    deps = [d["deployment_id"] for d in w["deployments"]]
    tok = {d["deployment_id"]: [t["token"] for t in w["teams"] if t["team_id"] == d["team_id"]][0]
           for d in w["deployments"]}
    s = _par_get(c, tm, "GET /summary?as_of", [("/summary", OPS, {"as_of": days[i % len(days)]}) for i in range(50)])
    for i in range(len(days)):
        assert s[i].json() == m.summary(as_of=days[i]), days[i]
    rs = _par_get(c, tm, "GET /exposures?as_of", [("/exposures", OPS, {"limit": 500, "as_of": days[i % len(days)]})
                                                  for i in range(25)] +
                  [("/exposures", tok[deps[i]], {"limit": 500, "as_of": days[i % len(days)]}) for i in range(25)])
    for i in range(len(days)):
        assert rs[i].json()["exposures"] == m.exposures(as_of=days[i])[:500], days[i]
    rs = _par_get(c, tm, "GET /exposures?ecosystem&after&as_of",
                  [("/exposures", OPS, {"limit": 500, "ecosystem": ECOS[i % 4], "after": deps[i * 6] + "/ADV-300",
                                        "as_of": days[i % len(days)]}) for i in range(50)])
    for i in range(4):
        e, a = ECOS[i], days[i % len(days)]
        exp = [x for x in m.exposures(ecosystem=e, as_of=a)
               if (x["deployment_id"], x["advisory_id"]) > (deps[i * 6], "ADV-300")][:500]
        assert rs[i].json()["exposures"] == exp, (e, a)
    rs = _par_get(c, tm, "GET /deployments?as_of", [("/deployments/" + deps[i * 6], OPS, {"as_of": days[i % len(days)]})
                                                    for i in range(50)])
    for i, r in enumerate(rs):
        assert r.json()["deployment"] == m.deployment_record(deps[i * 6], as_of=days[i % len(days)]), (i, days)


def _plan(api, tm, m, day, slots):
    t0 = time.perf_counter()
    r = api.plan(day, slots)
    tm.note("POST /plans", time.perf_counter() - t0, "day %d slots %d" % (day, slots))
    p = ok(r, 201)["plan"]
    bad = m.check_plan(day, slots, p["upgrades"], rule4=False)
    assert not bad, bad[:3]
    return p["upgrades"]


def _quarter(api, rng, req_of, runs_of, ndays, read_days):
    tm = Timed()
    w = full_world(rng)
    _timed_reset(api, tm, w)
    m = Model(w, history=set(read_days))
    c = _client()
    pkgs = [_pk(ECOS[i % 4], "pkg-%02d" % i) for i in range(100)]
    vers = {pk: _vers(pk[0] if isinstance(pk, tuple) else "plain") for pk in pkgs}
    rel = []
    for i, pk in enumerate(pkgs):
        for j, v in enumerate(vers[pk]):
            b = _entry(pk, v)
            b.update({"day": 0, "requires": req_of(i, j, pkgs, vers)})
            rel.append(("/releases", FEED, b))
    for r in _par_post(c, tm, "POST /releases", rel):
        assert r.status_code == 201, r.text
    for (_, _, b), pk in zip(rel, [pk for pk in pkgs for _ in range(30)]):
        m.release(pk, b["version"], 0, requires=b["requires"])
    scans = []
    for d in w["deployments"]:
        runs = runs_of(d["deployment_id"], pkgs, vers)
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
    for day in range(1, ndays):
        if day % 7 == 0:
            aid = rng.choice(sorted(a for a in m.adv if m.adv[a]["exploited_day"] is None))
            ok(api.exploited(aid, day))
            m.exploited(aid, day)
        if day % 5 == 0:
            d = rng.choice(w["deployments"])["deployment_id"]
            f = {"criticality": rng.randint(1, 5), "windows": sorted(rng.sample(range(7), rng.randint(1, 4)))}
            ok(api.change(d, day, **f))
            m.change(d, day, **f)
        ups = _plan(api, tm, m, day, rng.randint(5, 80))
        by = {}
        for u in ups:
            by.setdefault(u["deployment_id"], []).append(u)
        items = []
        for d, us in sorted(by.items())[:30]:
            runs = dict(m.runs[d])
            for u in us:
                runs[_pk(u["ecosystem"], u["package"])] = u["version"]
            m.scan(d, runs, day)
            items.append(("/deployments/%s/scans" % d, SCAN,
                          {"day": day, "packages": [_entry(pk, v) for pk, v in runs.items()]}))
        for r in _par_post(c, tm, "POST /scans", items):
            assert r.status_code == 200, r.text
    _reads_as_of(c, tm, m, w, read_days)
    assert api.exposures_all() == m.exposures()
    assert api.summary() == m.summary()
    # obligations 84/85: export within 1 s, import within 10 s, history and requirements kept
    t0 = time.perf_counter()
    doc = c.get("/_test/export").content
    tm.note("GET /_test/export", time.perf_counter() - t0)
    api.reset(w)
    t0 = time.perf_counter()
    r = api.call("POST", "/_test/import", None, raw=doc, key=None)
    tm.note("import", time.perf_counter() - t0)
    assert r.status_code == 204, r.text[:200]
    _reads_as_of(c, tm, m, w, read_days)
    c.close()
    tm.check()


def test_full_size_requirements_and_history(raw_api):
    rng = random.Random(31)

    def req_of(i, j, pkgs, vers):
        if j % 3 == 0:
            return []
        out = []
        for k in rng.sample(range(1, 25), rng.randint(1, 10)):
            t = i + 4 * k
            if t < 100:
                vs = vers[pkgs[t]]
                lo = rng.choice([None, vs[rng.randrange(5)]])
                out.append({"package": "pkg-%02d" % t, "range": R(lo, None)})
        return out

    def runs_of(d, pkgs, vers):
        e = rng.randrange(4)
        own = [pk for i, pk in enumerate(pkgs) if i % 4 == e]
        pick = rng.sample(own, 20) + rng.sample([pk for pk in pkgs if pk not in own], 10)
        return {pk: rng.choice(vers[pk][:20]) for pk in pick}

    _quarter(raw_api, rng, req_of, runs_of, 180, [0, 17, 61, 90, 133, 179])


def test_full_size_built_against_via(raw_api):
    """Each deployment runs 25 packages of one ecosystem, each requiring the next ten in that chain (exponentially many
    paths from the single top), plus 5 top-level others; advisories land on the bottom of the chain."""
    rng = random.Random(37)

    def req_of(i, j, pkgs, vers):
        return [{"package": "pkg-%02d" % (i + 4 * k), "range": R(None, None)} for k in range(1, 11) if i + 4 * k < 100]

    def runs_of(d, pkgs, vers):
        e = int(d[-3:]) % 4
        chain = [pk for i, pk in enumerate(pkgs) if i % 4 == e]
        other = rng.sample([pk for pk in pkgs if pk not in chain], 5)
        return {pk: rng.choice(vers[pk][:20]) for pk in chain + other}

    _quarter(raw_api, rng, req_of, runs_of, 40, [0, 13, 26, 39])
