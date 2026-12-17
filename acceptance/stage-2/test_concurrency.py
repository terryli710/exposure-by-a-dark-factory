"""§1 'The following apply to all operations, including concurrent requests and retries'; §2 50 in flight."""
import concurrent.futures as cf

import httpx

from lib import BASE, FEED, OPS, SCAN, Model, err, new_key, ok, world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


def _post(path, token, body, key):
    with httpx.Client(base_url=BASE, timeout=10) as c:
        r = c.post(path, json=body, headers={"Authorization": "Bearer " + token, "Idempotency-Key": key})
        return r.status_code, r.json()


def _par(n, fn):
    with cf.ThreadPoolExecutor(n) as ex:
        return list(ex.map(fn, range(n)))


def test_same_key_parallel_one_effect(api):
    """§12 replay under concurrency: 30 identical requests with one key give one effect and one response."""
    ok(api.release("libz", "1.0.0", 0))
    res = _par(30, lambda i: _post("/plans", OPS, {"day": 3, "slots": 2}, "same-plan"))
    assert all(r == res[0] for r in res) and res[0][0] == 201, res[:3]
    res = _par(30, lambda i: _post("/releases", FEED, {"package": "q", "version": "1.0.0", "day": 3}, "same-rel"))
    assert all(r == res[0] for r in res) and res[0][0] == 201
    err(api.release("q", "1.0.0", 3), 409, "already_released")


def test_different_keys_parallel_one_success(api):
    """§6 already_released, §7 already_exists, §10 already_planned, §5 token_taken under 50 parallel requests."""
    cases = [
        ("/releases", FEED, {"package": "libz", "version": "1.0.0", "day": 1}, 201, "already_released"),
        ("/advisories", FEED, {"advisory_id": "A1", "package": "libz", "ranges": [R(None, None)],
                               "severity": 50, "likelihood": 1, "day": 1}, 201, "already_exists"),
        ("/plans", OPS, {"day": 1, "slots": 5}, 201, "already_planned"),
        ("/advisories/A1/exploited", FEED, {"day": 1}, 200, "already_exploited"),
    ]
    for path, tok, body, good, code in cases:
        res = _par(50, lambda i: _post(path, tok, body, new_key()))
        assert sum(1 for s, _ in res if s == good) == 1, (path, [s for s, _ in res])
        assert all(s == good or (s == 409 and j["error"]["code"] == code) for s, j in res)
    res = _par(20, lambda i: _post("/tokens", OPS, {"team_id": "t%d" % (1 + i % 2), "token": "same-new", "day": 1},
                                  new_key()))
    assert sum(1 for s, _ in res if s == 200) == 1
    assert all(s == 200 or (s == 409 and j["error"]["code"] == "token_taken") for s, j in res)


def test_parallel_scans_match_model(raw_api):
    """§1 rules 1-2 with 50 requests in flight: scans of many deployments and publications at once."""
    api = raw_api
    deps = [{"deployment_id": "c%02d" % i, "team_id": "t1", "criticality": 1 + i % 5, "windows": [i % 7]}
            for i in range(50)]
    w = world(deps=deps)
    api.reset(w)
    m = Model(w)
    for v in ("1.0.0", "1.1.0", "2.0.0"):
        for p in ("pa", "pb"):
            ok(api.release(p, v, 0)); m.release(p, v, 0)
    def scan(i):
        runs = {"pa": ["1.0.0", "1.1.0", "2.0.0"][i % 3], "pb": "1.0.0"}
        return _post("/deployments/c%02d/scans" % i, SCAN,
                     {"day": 1, "packages": [{"package": p, "version": v} for p, v in runs.items()]}, new_key())
    advs = [("AP%d" % i, "pa" if i % 2 else "pb", [R(None, ["1.1.0", "2.0.0"][i % 2])], 10 * i, 1) for i in range(10)]

    def mixed(i):
        if i < 50:
            return scan(i)
        a = advs[i - 50]
        return _post("/advisories", FEED, {"advisory_id": a[0], "package": a[1], "ranges": a[2], "severity": a[3],
                                           "likelihood": 1, "day": 1}, new_key())
    with cf.ThreadPoolExecutor(50) as ex:
        res = list(ex.map(mixed, range(60)))
    assert all(s in (200, 201) for s, _ in res), [r for r in res if r[0] not in (200, 201)][:3]
    for i in range(50):
        m.scan("c%02d" % i, {"pa": ["1.0.0", "1.1.0", "2.0.0"][i % 3], "pb": "1.0.0"}, 1)
    for a in advs:
        m.advisory(*a)
    assert api.exposures_all() == m.exposures()
    assert api.summary() == m.summary()


def test_parallel_stale_race(api):
    """§3 stale_time under concurrency: a request is refused only when a higher day was accepted, refused ones
    change nothing, and the highest day ends at the highest accepted."""
    def rel(i):
        return _post("/releases", FEED, {"package": "race", "version": "1.0.%d" % i, "day": i % 10}, new_key())
    res = _par(50, rel)
    accepted = [i for i, (s, _) in enumerate(res) if s == 201]
    for i, (s, j) in enumerate(res):
        assert s == 201 or (s == 409 and j["error"]["code"] == "stale_time"), (s, j)
    assert api.summary()["day"] == max(i % 10 for i in accepted)
    for i in range(50):
        r = api.release("race", "1.0.%d" % i, 9)
        if i in accepted:
            err(r, 409, "already_released")
        else:
            ok(r, 201)
