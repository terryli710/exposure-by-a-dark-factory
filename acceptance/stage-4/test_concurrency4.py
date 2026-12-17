"""§1 "The following apply to all operations, including concurrent requests and retries" with the stage-4 requests:
50 in flight (§2)."""
import concurrent.futures as cf

import httpx

from lib import BASE, FEED, OPS, SCAN, new_key, ok, world
from lib4 import R
from model4 import Model4, compare4


def _post(path, token, body, key):
    with httpx.Client(base_url=BASE, timeout=10) as c:
        r = c.post(path, json=body, headers={"Authorization": "Bearer " + token, "Idempotency-Key": key})
        return r.status_code, r.json()


def _par(n, fn):
    with cf.ThreadPoolExecutor(n) as ex:
        return list(ex.map(fn, range(n)))


def test_parallel_late_scans_and_acceptances(raw_api):
    """50 late scans of 50 deployments (days spread under the highest day) at once, then 50 acceptances at once; reads
    for every day equal the oracle (the order within a day is free only between different deployments)."""
    api = raw_api
    deps = [{"deployment_id": "c%02d" % i, "team_id": "t1", "criticality": 1 + i % 5, "windows": [i % 7]}
            for i in range(50)]
    w = world(deps=deps)
    api.reset(w)
    m = Model4(w)
    for v in ("1.0.0", "1.2.0"):
        ok(api.release("pa", v, 0))
        m.release("pa", v, 0)
    ok(api.advisory("A1", "pa", [R(None, "1.2.0")], 80, 0))
    m.advisory("A1", "pa", [R(None, "1.2.0")], 80, 0)
    for i in range(50):
        ok(api.scan("c%02d" % i, {"pa": "1.0.0"}, 1))
        m.scan("c%02d" % i, {"pa": "1.0.0"}, 1)
    ok(api.release("pa", "1.3.0", 14))
    m.release("pa", "1.3.0", 14)

    def late(i):
        v = "1.2.0" if i % 2 else "1.0.0"
        return _post("/deployments/c%02d/scans" % i, SCAN, {"day": 1 + i % 13, "packages": [{"package": "pa", "version": v}]},
                     new_key())
    res = _par(50, late)
    assert all(s == 200 for s, _ in res), res[:3]
    for i in range(50):
        m.scan("c%02d" % i, {"pa": "1.2.0" if i % 2 else "1.0.0"}, 1 + i % 13)
    acc = _par(50, lambda i: _post("/acceptances", OPS,
                                   {"deployment_id": "c%02d" % (i // 2 * 2), "advisory_id": "A1", "until": 14 + i,
                                    "day": 14}, new_key()))
    assert all(s == 201 for s, _ in acc), acc[:3]
    for i in range(50):
        m.accept("c%02d" % (i // 2 * 2), "A1", 14 + i, 14)
    compare4(api, m)
    for a in range(15):
        compare4(api, m, as_of=a)
        compare4(api, m, as_of=a, known=14)


def test_same_key_parallel_stage4(api):
    """§12 under concurrency: 30 identical amendments, withdrawals, flags with since and acceptances with one key each
    give one effect and one response."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.advisory("A1", "libz", [R(None, None)], 50, 0))
    ok(api.advisory("A2", "libz", [R(None, None)], 50, 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 1))
    for path, tok, body, good in [
            ("/advisories/A1/amendments", FEED, {"day": 2, "severity": 90}, 200),
            ("/advisories/A2/exploited", FEED, {"day": 2, "since": 1}, 200),
            ("/acceptances", OPS, {"deployment_id": "d1", "advisory_id": "A1", "until": 9, "day": 2}, 201),
            ("/advisories/A1/withdrawal", FEED, {"day": 3}, 200)]:
        k = new_key()
        res = _par(30, lambda i: _post(path, tok, body, k))
        assert all(r == res[0] for r in res) and res[0][0] == good, (path, res[:2])
    a = ok(api.get("/advisories/A1", OPS))["advisory"]
    assert (a["severity"], a["amended_day"], a["withdrawn_day"]) == (90, 2, 3)


def test_parallel_withdraw_and_flag(api):
    """Many withdrawals of one advisory with different keys: one 200, the rest 409 withdrawn."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.advisory("A1", "libz", [R(None, None)], 50, 0))
    res = _par(40, lambda i: _post("/advisories/A1/withdrawal", FEED, {"day": 1}, new_key()))
    assert sum(1 for s, _ in res if s == 200) == 1
    assert all(s == 200 or (s == 409 and j["error"]["code"] == "withdrawn") for s, j in res)
