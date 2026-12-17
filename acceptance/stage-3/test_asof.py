"""Stage 3 "Reading the past": as_of on GET /exposures, GET /summary and GET /deployments/{id}.
Rulings P4 (text and order), P5 (who), P6 (floor), P11 (same-day requests, highest accepted day)."""
import random

import pytest

from lib import FEED, OPS, SCAN, T1, T2, Model, err, ok, world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
Q = lambda p, i=None, f=None: {"package": p, "range": R(i, f)}  # noqa: E731
PATHS = ["/exposures", "/summary", "/deployments/d1"]


def _get(api, path, tok, **params):
    return api.get(path, tok, params=params)


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("bad", ["-1", "abc", "1.5", "", "+1", "01", " 1", "1e0", "0x1", "6", "99999999999999999999"])
def test_bad_as_of_is_422(api, path, bad):
    """"a day, an integer from 0 to the highest accepted day. Anything else is 422 validation_failed" (P4: canonical
    decimal, as for limit). The highest accepted day here is 5."""
    ok(api.release("libz", "1.0.0", 5))
    err(_get(api, path, OPS, as_of=bad), 422, "validation_failed")


@pytest.mark.parametrize("path", PATHS)
def test_repeated_as_of_is_422(api, path):
    """P4/R10: a repeated query parameter is not a day."""
    ok(api.release("libz", "1.0.0", 5))
    r = api.call("GET", path + "?as_of=1&as_of=1", OPS)
    err(r, 422, "validation_failed")


def test_as_of_bounds_after_reset(api):
    """After a reset the highest accepted day is 0 (P11): as_of 0 answers, 1 is 422."""
    for p in PATHS:
        ok(_get(api, p, OPS, as_of="0"))
        err(_get(api, p, OPS, as_of="1"), 422, "validation_failed")
    assert api.summary(as_of=0) == {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    d = api.deployment("d1", as_of=0)
    assert d["packages"] == [] and d["last_scan_day"] is None


def test_as_of_past_day_before_any_advisory(api):
    """"GET /exposures and GET /summary accept an as_of query parameter: a day, an integer from 0 to the highest
    accepted day" — also when no advisory exists (amendment 4, after code was seen: auditor 64fc3fa). Past days
    with releases and scans but no advisory, then again once an advisory arrives later."""
    zero = lambda d: {"day": d, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}  # noqa: E731
    ok(api.release("libz", "1.0.0", 1))
    ok(api.scan("d1", {"libz": "1.0.0"}, 2))
    ok(api.change("d1", 4, criticality=2))
    for phase in ("none", "later"):
        for a in range(0, 5):
            assert api.summary(as_of=a) == zero(a), (phase, a)
            assert api.exposures_all(as_of=a) == [], (phase, a)
            assert api.exposures_all(token=T1, as_of=a) == [], (phase, a)
            ok(_get(api, "/deployments/d1", OPS, as_of=a))
        assert api.deployment("d1", as_of=2)["last_scan_day"] == 2
        if phase == "none":
            ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 50, 5), 201)
    assert api.summary(as_of=5)["open_exposures"] == 1


def test_highest_day_rises_only_with_accepted_requests(api):
    """"from 0 to the highest accepted day": refusals and replays do not raise it; every 200/201 does (P11)."""
    ok(api.release("libz", "1.0.0", 3, key="k-one"))
    err(api.release("libz", "1.0.0", 7), 409, "already_released")
    err(api.post("/releases", FEED, {"package": "libz", "version": "x", "day": 8}), 422, "validation_failed")
    err(api.scan("nope", {"libz": "1.0.0"}, 9), 404, "not_found")
    err(api.plan(9, -1), 422, "validation_failed")
    ok(api.release("libz", "1.0.0", 3, key="k-one"))                   # replay
    err(_get(api, "/summary", OPS, as_of=4), 422, "validation_failed")
    assert api.summary(as_of=3)["day"] == 3
    ok(api.plan(6, 1), 201)
    assert api.summary(as_of=6)["day"] == 6
    ok(api.change("d1", 8, criticality=2))
    assert api.summary(as_of=8)["day"] == 8
    err(_get(api, "/exposures", OPS, as_of=9), 422, "validation_failed")


def test_as_of_check_order(api):
    """§4 order with P4: token, caller, path id, then limit, after, as_of."""
    ok(api.release("libz", "1.0.0", 2))
    for path in PATHS:
        err(_get(api, path, None, as_of="x"), 401, "unauthenticated")
        err(_get(api, path, "wrong-tok", as_of="x"), 401, "unauthenticated")
        err(_get(api, path, FEED, as_of="x"), 403, "forbidden")
    err(_get(api, "/summary", T1, as_of="x"), 403, "forbidden")
    err(_get(api, "/summary", T1, as_of=1), 403, "forbidden")
    err(_get(api, "/deployments/nope", OPS, as_of="x"), 404, "not_found")
    err(_get(api, "/deployments/d3", T1, as_of="x"), 404, "not_found")
    err(_get(api, "/deployments/d3", T1, as_of=1), 404, "not_found")
    err(_get(api, "/exposures", OPS, limit=0, as_of=1), 422, "validation_failed")
    err(_get(api, "/exposures", OPS, after="bad", as_of=1), 422, "validation_failed")
    err(_get(api, "/exposures", OPS, limit=5, as_of=3), 422, "validation_failed")


def _scenario(api):
    """A week of a small fleet, driven through the service and the oracle (history of every day)."""
    w = world()
    api.reset(w)
    m = Model(w)

    def do(r, fn, *a, **k):
        ok(r)
        fn(*a, **k)

    do(api.release("libz", "1.0.0", 0), m.release, "libz", "1.0.0", 0)
    do(api.release("libz", "2.0.0", 0), m.release, "libz", "2.0.0", 0)
    do(api.release("api", "1.0.0", 0, requires=[Q("libz")]), m.release, "api", "1.0.0", 0, requires=[Q("libz")])
    do(api.release("libz", "1.0", 0, eco="heron"), m.release, ("heron", "libz"), "1.0", 0)
    do(api.advisory("A1", "libz", [R(None, "2.0.0")], 95, 1), m.advisory, "A1", "libz", [R(None, "2.0.0")], 95, 1)
    do(api.advisory("A2", "libz", [R(None, "2.0")], 50, 1, eco="heron"),
       m.advisory, "A2", ("heron", "libz"), [R(None, "2.0")], 50, 1)
    do(api.scan("d1", {"libz": "1.0.0"}, 2), m.scan, "d1", {"libz": "1.0.0"}, 2)
    do(api.scan("d3", {("heron", "libz"): "1.0"}, 2), m.scan, "d3", {("heron", "libz"): "1.0"}, 2)
    do(api.scan("d1", {"libz": "1.0.0", "api": "1.0.0"}, 3), m.scan, "d1", {"libz": "1.0.0", "api": "1.0.0"}, 3)
    do(api.change("d1", 4, criticality=5, windows=[2]), m.change, "d1", 4, criticality=5, windows=[2])
    do(api.exploited("A1", 5), m.exploited, "A1", 5)
    do(api.scan("d2", {"libz": "1.0.0"}, 5), m.scan, "d2", {"libz": "1.0.0"}, 5)
    do(api.scan("d1", {"libz": "2.0.0", "api": "1.0.0"}, 9), m.scan, "d1", {"libz": "2.0.0", "api": "1.0.0"}, 9)
    do(api.change("d3", 12, criticality=1), m.change, "d3", 12, criticality=1)
    return m


def test_history_by_hand(raw_api):
    """"the fleet as it stood at the end of that day, after every request whose day was at most as_of, and nothing
    later": version and via then; exploited = exploited_day <= as_of; overdue = as_of > fix_by; summary day = as_of
    with weights on that day; deployment record with criticality, windows, latest scan up to that day and its day."""
    api = raw_api
    _scenario(api)
    ex = lambda a, **k: {(e["deployment_id"], e["advisory_id"]): e for e in api.exposures_all(as_of=a, **k)}  # noqa
    assert ex(1) == {}
    e2 = ex(2)
    assert set(e2) == {("d1", "A1"), ("d3", "A2")}
    assert e2[("d1", "A1")]["via"] == ["libz"] and e2[("d1", "A1")]["exploited"] is False
    assert e2[("d1", "A1")]["fix_by"] == 9 and e2[("d1", "A1")]["overdue"] is False
    assert ex(3)[("d1", "A1")]["via"] == ["api"]
    assert ex(5)[("d1", "A1")]["exploited"] is True and ex(4)[("d1", "A1")]["exploited"] is False
    assert ex(8)[("d1", "A1")]["overdue"] is False
    assert ("d1", "A1") not in ex(9) and ex(9)[("d2", "A1")]["overdue"] is False
    assert ex(12)[("d2", "A1")]["fix_by"] == 12 and ex(12)[("d2", "A1")]["overdue"] is False
    s = api.summary(as_of=4)
    # d1: crit 5 x sev 95 (day 4: not yet exploited, not overdue); d3: crit 5 x 50
    assert s == {"day": 4, "open_exposures": 2, "overdue": 0, "exploited_open": 0, "risk": 5 * 95 + 5 * 50}
    s = api.summary(as_of=6)
    assert s == {"day": 6, "open_exposures": 3, "overdue": 0, "exploited_open": 2,
                 "risk": 5 * 95 * 10 + 1 * 95 * 10 + 5 * 50}
    d = api.deployment("d1", as_of=1)
    assert d["criticality"] == 3 and d["windows"] == [0, 3] and d["packages"] == [] and d["last_scan_day"] is None
    d = api.deployment("d1", as_of=3)
    assert d["criticality"] == 3 and d["last_scan_day"] == 3
    assert [p["package"] for p in d["packages"]] == ["api", "libz"]
    d = api.deployment("d1", as_of=4)
    assert d["criticality"] == 5 and d["windows"] == [2] and d["last_scan_day"] == 3
    d = api.deployment("d1", as_of=8)
    assert d["last_scan_day"] == 3 and {p["package"]: p["version"] for p in d["packages"]}["libz"] == "1.0.0"
    assert api.deployment("d3", as_of=11)["criticality"] == 5 and api.deployment("d3", as_of=12)["criticality"] == 1


def test_history_matches_oracle_every_day(raw_api):
    """Every day from 0 to the highest, every read and filter (team, deployment_id, ecosystem, limit/after pages):
    "Every other query parameter of GET /exposures applies as without as_of" (P5: teams may use as_of)."""
    api = raw_api
    m = _scenario(api)
    for a in range(0, m.day + 1):
        assert api.exposures_all(as_of=a) == m.exposures(as_of=a), a
        assert api.exposures_all(as_of=a, limit=1) == m.exposures(as_of=a), a
        assert api.exposures_all(token=T1, as_of=a) == m.exposures(team="t1", as_of=a), a
        assert api.exposures_all(token=T2, as_of=a, ecosystem="heron") == \
            m.exposures(team="t2", ecosystem="heron", as_of=a), a
        assert api.exposures_all(as_of=a, deployment_id="d1") == \
            [e for e in m.exposures(as_of=a) if e["deployment_id"] == "d1"], a
        assert api.summary(as_of=a) == m.summary(as_of=a), a
        for d in ("d1", "d2", "d3"):
            assert api.deployment(d, as_of=a) == m.deployment_record(d, as_of=a), (d, a)
        assert api.deployment("d1", as_of=a, token=T1) == m.deployment_record("d1", as_of=a)
    assert api.exposures_all(as_of=m.day) == api.exposures_all()
    assert api.summary(as_of=m.day) == api.summary()
    assert api.deployment("d1", as_of=m.day) == api.deployment("d1")


def test_same_day_requests_after_a_read_are_included(api):
    """P11: a read with as_of shows every accepted request with day <= as_of at the moment of the read, later
    same-day requests included."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 50, 1))
    ok(api.scan("d1", {"libz": "1.0.0"}, 3))
    assert len(api.exposures_all(as_of=3)) == 1
    ok(api.scan("d2", {"libz": "1.0.0"}, 3))
    assert len(api.exposures_all(as_of=3)) == 2
    assert api.deployment("d2", as_of=3)["last_scan_day"] == 3
    ok(api.scan("d2", {}, 3))
    assert len(api.exposures_all(as_of=3)) == 1


def test_history_survives_export_import(api):
    """§13 with stage 3: an export of a stage-3 service carries its history; after reset and import every past day
    reads the same (P6: no floor) and requirements are kept."""
    m = _scenario(api)
    before = {a: (api.exposures_all(as_of=a), api.summary(as_of=a), api.deployment("d1", as_of=a))
              for a in range(m.day + 1)}
    doc = api.get("/_test/export").content
    api.reset(world())
    r = api.call("POST", "/_test/import", None, raw=doc, key=None)
    assert r.status_code == 204, r.text
    for a, v in before.items():
        assert (api.exposures_all(as_of=a), api.summary(as_of=a), api.deployment("d1", as_of=a)) == v, a
    err(_get(api, "/summary", OPS, as_of=m.day + 1), 422, "validation_failed")
    err(api.release("api", "1.0.0", m.day), 409, "already_released")
    ok(api.release("api", "2.0.0", m.day, requires=[Q("libz", "2.0.0")]))
    ok(api.scan("d2", {"libz": "1.0.0", "api": "2.0.0"}, m.day))
    assert [e["via"] for e in api.exposures_all(deployment_id="d2")] == [["api"]]


@pytest.mark.parametrize("seed", range(4))
def test_random_history(raw_api, seed):
    """Random quarters in four ecosystems with requirements, changes, scans, exploits, yanks and freezes: every past
    day of every read matches the oracle."""
    rng = random.Random(500 + seed)
    api = raw_api
    deps = [{"deployment_id": "d%d" % i, "team_id": "t1" if i % 2 else "t2", "criticality": rng.randint(1, 5),
             "windows": sorted(rng.sample(range(7), 2))} for i in range(5)]
    w = world(deps=deps)
    api.reset(w)
    m = Model(w)
    ecos = {"plain": ["1.0.0", "2.0.0", "3.0.0"], "wren": ["1.0.0-a", "1.0.0", "2.0.0"],
            "heron": ["1.0", "2.0", "2.0.post1"], "crane": ["1.0", "1.0-1", "2:1"]}
    names = ["a", "b", "c"]
    pk = lambda e, n: n if e == "plain" else (e, n)  # noqa: E731
    day, nadv = 0, 0
    for _ in range(120):
        e, n = rng.choice(list(ecos)), rng.choice(names)
        op = rng.random()
        if op < 0.2:
            v = rng.choice(ecos[e])
            if m.released_as(pk(e, n), v) is None:
                req = [Q(q, rng.choice([None, ecos[e][0]]), None) for q in rng.sample(names, 2) if q != n]
                ok(api.release(n, v, day, eco=e, requires=req), 201)
                m.release(pk(e, n), v, day, requires=req)
        elif op < 0.3:
            rg = [R(None, ecos[e][rng.randint(1, 2)])]
            sev = rng.choice([20, 50, 75, 95])
            ok(api.advisory("A%d" % nadv, n, rg, sev, day, eco=e), 201)
            m.advisory("A%d" % nadv, pk(e, n), rg, sev, day)
            nadv += 1
        elif op < 0.55:
            d = rng.choice(deps)["deployment_id"]
            # stage-1 §8: only released versions may be scanned (else 409 unknown_release)
            picks = sorted({(rng.choice(list(ecos)), rng.choice(names)) for _ in range(rng.randint(0, 4))})
            runs = {}
            for e2, n2 in picks:
                rel = [v for v in ecos[e2] if m.released_as(pk(e2, n2), v) is not None]
                if rel:
                    runs[pk(e2, n2)] = rng.choice(rel)
            ok(api.scan(d, runs, day), 200)
            m.scan(d, runs, day)
        elif op < 0.62:
            d = rng.choice(deps)["deployment_id"]
            f = {"criticality": rng.randint(1, 5)}
            if rng.random() < 0.5:
                f["windows"] = sorted(rng.sample(range(7), rng.randint(1, 3)))
            ok(api.change(d, day, **f))
            m.change(d, day, **f)
        elif op < 0.67 and m.adv:
            a = rng.choice(sorted(m.adv))
            if m.adv[a]["exploited_day"] is None:
                ok(api.exploited(a, day))
                m.exploited(a, day)
        elif op < 0.72:
            rel = sorted(m.allowed_targets(pk(e, n)))
            if rel:
                ok(api.yank(n, rel[0], day, eco=e), 200)
                m.yank(pk(e, n), rel[0], day)
        elif op < 0.75:
            d = rng.choice(deps)["deployment_id"]
            ok(api.freeze(d, day, day + 2, day), 201)
            m.freeze(d, day, day + 2, day)
        else:
            day += rng.choice([1, 1, 2, 5, 9])
    for a in range(m.day + 1):
        assert api.exposures_all(as_of=a) == m.exposures(as_of=a), a
        assert api.summary(as_of=a) == m.summary(as_of=a), a
        for d in deps:
            dd = d["deployment_id"]
            assert api.deployment(dd, as_of=a) == m.deployment_record(dd, as_of=a), (dd, a)
    assert api.summary() == m.summary()


def test_as_of_does_not_change_state(api):
    """Reads with as_of change nothing: the highest accepted day and the current reads stay."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 50, 1))
    ok(api.scan("d1", {"libz": "1.0.0"}, 4))
    now = (api.exposures_all(), api.summary())
    for a in range(5):
        api.exposures_all(as_of=a)
        api.summary(as_of=a)
    assert (api.exposures_all(), api.summary()) == now
    err(api.release("libz", "2.0.0", 3), 409, "stale_time")
    ok(api.post("/deployments/d1/scans", SCAN, {"day": 4, "packages": []}))


def test_past_via_uses_releases_published_by_then(api):
    """P12 / obligation 117 (9e40caa): as of a past day, requirements and via come only from releases accepted with
    day <= as_of. A version must be released before a scan may report it (stage-1 §8: otherwise 409 unknown_release),
    so the release with requires comes on day 4 and the first scan running it on day 4 or later."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 50, 1))
    ok(api.scan("d1", {"libz": "1.0.0"}, 2))
    err(api.scan("d1", {"libz": "1.0.0", "app": "3.0.0"}, 3), 409, "unknown_release")
    ok(api.release("app", "3.0.0", 4, requires=[Q("libz")]))
    ok(api.scan("d1", {"libz": "1.0.0", "app": "3.0.0"}, 5))
    for a in (2, 3, 4):
        assert [e["via"] for e in api.exposures_all(as_of=a)] == [["libz"]], a
    assert [e["via"] for e in api.exposures_all(as_of=5)] == [["app"]]
    assert [e["via"] for e in api.exposures_all()] == [["app"]]
    assert [e["opened_day"] for e in api.exposures_all(as_of=5)] == [2]
