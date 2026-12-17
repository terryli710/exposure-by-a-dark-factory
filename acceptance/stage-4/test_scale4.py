"""Stage 4 at the §2 limits (they continue): 20 teams, 300 deployments x 30 packages, 100 packages x 30 releases in four
ecosystems, 600 advisories of 10 ranges, 180 days; with amendments every day, flags with since, withdrawals,
acceptances and 50 late scans at the end. §2 "Every request is answered within 1 s" with 50 in flight per read kind:
as_of / known reads at the lowest day and in the middle, deployments as_of, plans, export; import within 10 s. Answers
checked against the replay oracle."""
import random
import time

from lib import FEED, OPS, SCAN, ok
from model4 import Model4
from test_scale import Timed, _client, _par_get, _par_post, _timed_reset, full_world
from test_scale3 import ECOS, _entry, _pk, _vers

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
DAYS = 180


def _post_all(c, tm, kind, items, good):
    for r in _par_post(c, tm, kind, items):
        assert r.status_code == good, (kind, r.status_code, r.text[:200])


def _reads(c, tm, w, pairs):
    deps = [d["deployment_id"] for d in w["deployments"]]
    tok = {d["deployment_id"]: [t["token"] for t in w["teams"] if t["team_id"] == d["team_id"]][0]
           for d in w["deployments"]}
    out = {}

    def prm(p, **kw):
        a, k = p
        q = dict(kw)
        if a is not None:
            q["as_of"] = a
        if k is not None:
            q["known"] = k
        return q
    rs = _par_get(c, tm, "GET /summary as_of/known", [("/summary", OPS, prm(pairs[i % len(pairs)])) for i in range(50)])
    for i in range(len(pairs)):
        out[("s", pairs[i])] = rs[i].json()
    rs = _par_get(c, tm, "GET /exposures as_of/known",
                  [("/exposures", OPS, prm(pairs[i % len(pairs)], limit=500)) for i in range(25)] +
                  [("/exposures", tok[deps[i * 7]], prm(pairs[i % len(pairs)], limit=500)) for i in range(25)])
    for i in range(len(pairs)):
        out[("e", pairs[i])] = rs[i].json()["exposures"]
    rs = _par_get(c, tm, "GET /exposures ecosystem/after as_of/known",
                  [("/exposures", OPS, prm(pairs[i % len(pairs)], limit=500, ecosystem=ECOS[i % 4],
                                           after=deps[i * 6] + "/ADV-300")) for i in range(50)])
    rs = _par_get(c, tm, "GET /deployments as_of",
                  [("/deployments/" + deps[i * 6], OPS, {"as_of": [0, 90, 170][i % 3]}) for i in range(50)])
    for i in range(3):
        out[("d", deps[i * 6], [0, 90, 170][i])] = rs[i].json()["deployment"]
    return out


def test_full_size_stage4_quarter(raw_api):
    api = raw_api
    rng = random.Random(41)
    tm = Timed()
    w = full_world(rng)
    _timed_reset(api, tm, w)
    m = Model4(w)
    c = _client()
    pkgs = [_pk(ECOS[i % 4], "pkg-%02d" % i) for i in range(100)]
    vers = {pk: _vers(pk[0] if isinstance(pk, tuple) else "plain") for pk in pkgs}
    rel = [("/releases", FEED, dict(_entry(pk, v), day=0)) for pk in pkgs for v in vers[pk]]
    _post_all(c, tm, "POST /releases", rel, 201)
    for pk in pkgs:
        for v in vers[pk]:
            m.release(pk, v, 0)
    runs = {}
    scans = []
    for d in w["deployments"]:
        dd = d["deployment_id"]
        runs[dd] = {pk: rng.choice(vers[pk][:20]) for pk in rng.sample(pkgs, 30)}
        scans.append(("/deployments/%s/scans" % dd, SCAN, {"day": 0, "packages": [_entry(pk, v) for pk, v in
                                                                                   runs[dd].items()]}))
        m.scan(dd, runs[dd], 0)
    _post_all(c, tm, "POST /scans", scans, 200)
    advs = []
    items = []
    for k in range(600):
        pk = pkgs[k % 100]
        vs = vers[pk]
        rg = []
        for _ in range(10):
            i = rng.randrange(len(vs) - 1)
            rg.append(R(vs[i] if rng.random() < 0.8 else None, vs[rng.randrange(i + 1, len(vs))]))
        b = _entry(pk, None)
        del b["version"]
        b.update({"advisory_id": "ADV-%03d" % k, "ranges": rg, "severity": rng.randint(0, 100),
                  "likelihood": rng.randint(0, 1000), "day": 0})
        items.append(("/advisories", FEED, b))
        advs.append((b["advisory_id"], pk))
        m.advisory(b["advisory_id"], pk, rg, b["severity"], 0, b["likelihood"])
    _post_all(c, tm, "POST /advisories", items, 201)
    live = [a for a, _ in advs]
    flagged = set()
    for day in range(1, DAYS):
        sc = []
        for dd in rng.sample(sorted(runs), 4):
            for pk in rng.sample(sorted(runs[dd], key=str), 5):
                runs[dd][pk] = rng.choice(vers[pk])
            sc.append(("/deployments/%s/scans" % dd, SCAN, {"day": day, "packages": [_entry(pk, v) for pk, v in
                                                                                      runs[dd].items()]}))
            m.scan(dd, dict(runs[dd]), day)
        _post_all(c, tm, "POST /scans", sc, 200)
        am = []
        for a in rng.sample(live, 3):
            pk = dict(advs)[a]
            vs = vers[pk]
            i = rng.randrange(len(vs) - 1)
            b = {"day": day, "severity": rng.randint(0, 100)} if rng.random() < 0.5 else \
                {"day": day, "ranges": [R(vs[i], vs[rng.randrange(i + 1, len(vs))]) for _ in range(10)]}
            am.append(("/advisories/%s/amendments" % a, FEED, b))
            m.amend(a, day, ranges=b.get("ranges"), severity=b.get("severity"))
        _post_all(c, tm, "POST /amendments", am, 200)
        if day % 7 == 0:
            a = rng.choice([x for x in live if x not in flagged])
            flagged.add(a)
            since = max(0, day - rng.randint(0, 6))
            ok(api.post("/advisories/%s/exploited" % a, FEED, {"day": day, "since": since}))
            m.exploited(a, day, since)
        if day % 30 == 0:
            for a in rng.sample(live, 2):
                ok(api.post("/advisories/%s/withdrawal" % a, FEED, {"day": day}))
                m.withdraw(a, day)
                live.remove(a)
        if day % 20 == 0:
            now = api.exposures_all()
            pick = rng.sample(now, min(30, len(now)))
            acc = [("/acceptances", OPS, {"deployment_id": e["deployment_id"], "advisory_id": e["advisory_id"],
                                          "until": day + rng.randint(0, 60), "day": day}) for e in pick]
            _post_all(c, tm, "POST /acceptances", acc, 201)
            for _, _, b in acc:
                m.accept(b["deployment_id"], b["advisory_id"], b["until"], day)
    # 50 late scans of 50 deployments, 1..14 days below the highest day
    hi = DAYS - 1
    late = []
    for i, dd in enumerate(sorted(runs)[:50]):
        d = hi - 1 - i % 14
        r2 = {pk: rng.choice(vers[pk][:20]) for pk in rng.sample(pkgs, 30)}
        late.append(("/deployments/%s/scans" % dd, SCAN, {"day": d, "packages": [_entry(pk, v) for pk, v in
                                                                                  r2.items()]}))
        m.scan(dd, r2, d)
    _post_all(c, tm, "POST /scans (late)", late, 200)
    pairs = [(0, 0), (0, hi), (90, 120), (170, hi), (hi - 10, hi - 10), (None, None)]
    before = _reads(c, tm, w, pairs)
    t0 = time.perf_counter()
    p = ok(api.plan(hi, 80), 201)["plan"]
    tm.note("POST /plans", time.perf_counter() - t0)
    assert p["upgrades"]
    t0 = time.perf_counter()
    doc = c.get("/_test/export").content
    tm.note("GET /_test/export", time.perf_counter() - t0)
    api.reset(w)
    t0 = time.perf_counter()
    r = api.call("POST", "/_test/import", None, raw=doc, key=None)
    tm.note("import", time.perf_counter() - t0)
    assert r.status_code == 204, r.text[:200]
    after = _reads(c, tm, w, pairs)
    c.close()
    tm.check()
    assert after == before, "reads differ after export -> reset -> import"
    # answers against the oracle (the plan adds only a day: it was the highest already)
    m.other(hi)
    for a, k in pairs:
        assert before[("s", (a, k))] == m.summary(as_of=a, known=k), (a, k)
    for a, k in [(0, hi), (90, 120), (hi - 10, hi - 10)]:
        assert before[("e", (a, k))] == m.exposures(as_of=a, known=k)[:500], (a, k)
    for key, rec in before.items():
        if key[0] == "d":
            assert rec == m.deployment(key[1], as_of=key[2]), key
