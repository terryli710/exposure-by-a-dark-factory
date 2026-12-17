"""§3 days/ranges/order, §6-§11 behaviour on small hand-built cases."""
import pytest

from lib import FEED, OPS, SCAN, T1, T2, Api, Model, err, ok, world, fix_by

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


# ------------------------------------------------------------- days ------
def test_stale_time_each_endpoint_changes_nothing(api):
    """§3 'A request whose day is lower than the highest day the service has accepted is refused with
    409 stale_time, changing nothing.'"""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.advisory("A1", "libz", [R(None, None)], 50, 0))
    ok(api.release("libz", "1.1.0", 24))   # stage 4: scans stale only beyond 14 days
    before = (api.exposures_all(), api.summary(), ok(api.get("/deployments/d1", OPS)))
    err(api.release("libz", "2.0.0", 9), 409, "stale_time")
    err(api.advisory("A2", "libz", [R(None, None)], 50, 9), 409, "stale_time")
    err(api.exploited("A1", 9), 409, "stale_time")
    err(api.scan("d1", {"libz": "1.0.0"}, 9), 409, "stale_time")
    err(api.change("d1", 9, criticality=5), 409, "stale_time")
    err(api.post("/tokens", OPS, {"team_id": "t1", "token": "nt-1", "day": 9}), 409, "stale_time")
    err(api.plan(9, 3), 409, "stale_time")
    assert (api.exposures_all(), api.summary(), ok(api.get("/deployments/d1", OPS))) == before
    ok(api.get("/deployments/d1", T1))                       # token unchanged
    ok(api.release("libz", "2.0.0", 24), 201)               # not released by the refused request
    ok(api.advisory("A2", "libz", [R(None, None)], 50, 24), 201)
    ok(api.exploited("A1", 24), 200)
    ok(api.plan(24, 3), 201)


def test_equal_day_accepted(api):
    """§3 only a day lower than the highest is stale."""
    ok(api.release("libz", "1.0.0", 4))
    ok(api.release("libz", "1.1.0", 4))
    ok(api.scan("d1", {"libz": "1.0.0"}, 4))
    ok(api.change("d1", 4, criticality=2))
    ok(api.plan(4, 1))


def test_day_rises_only_with_success(api):
    """§3 'The highest accepted day rises only with a 200 or 201 response.'"""
    ok(api.release("libz", "1.0.0", 1))
    err(api.release("libz", "1.0.0", 100), 409, "already_released")
    err(api.release("libz", "x", 100), 422, "validation_failed")
    err(api.scan("d1", {"libz": "7.7.7"}, 100), 409, "unknown_release")
    err(api.exploited("nope", 100), 404, "not_found")
    err(api.post("/releases", "bad", {"package": "q", "version": "1.0.0", "day": 100}), 401, "unauthenticated")
    err(api.post("/releases", SCAN, {"package": "q", "version": "1.0.0", "day": 100}), 403, "forbidden")
    err(api.post("/tokens", OPS, {"team_id": "t1", "token": FEED, "day": 100}), 409, "token_taken")
    ok(api.release("libz", "1.0.1", 2), 201)
    assert api.summary()["day"] == 2


def test_summary_day_is_request_day_not_clock(api):
    """§3 'The service takes the day from the request and never from its own clock.'"""
    assert api.summary()["day"] == 0
    ok(api.release("libz", "1.0.0", 123456))
    assert api.summary()["day"] == 123456


@pytest.mark.parametrize("d", [2 ** 53 + 1, 2 ** 64 + 5])
def test_large_day_exact(api, d):
    """§1 'Days are integers and all arithmetic is exact.' A day beyond 2^53 / 2^64 keeps exact fix_by (R8)."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, None)], 95, d))
    ex = api.exposures_all()
    assert ex[0]["opened_day"] == d and ex[0]["fix_by"] == d + 7
    assert api.summary()["day"] == d


# ------------------------------------------------------------ releases ---
def test_release_and_duplicate(api):
    """§6 response shape; 'Releasing a package and version that are already released is 409 already_released.'"""
    assert ok(api.release("libz", "1.2.0", 0), 201) == {"release": {"ecosystem": "plain", "package": "libz", "version": "1.2.0", "day": 0, "requires": []}}
    err(api.release("libz", "1.2.0", 0), 409, "already_released")
    err(api.release("libz", "1.2.0", 3), 409, "already_released")
    ok(api.release("libz", "1.2.1", 3), 201)
    ok(api.release("libx", "1.2.0", 3), 201)


# ---------------------------------------------------------- advisories ---
def test_advisory_shape_and_exploited(api):
    """§7 advisory response, exploited flag, already_exists, already_exploited, GET."""
    rng = [R("1.0.0", "1.2.0"), R(None, "0.5.0")]
    j = ok(api.advisory("A1", "libz", rng, 75, 3, lik=120), 201)
    exp = {"advisory_id": "A1", "ecosystem": "plain", "package": "libz", "ranges": rng, "severity": 75, "likelihood": 120,
           "published_day": 3, "exploited_day": None,
           "amended_day": None, "withdrawn_day": None}  # stage 4: always carries both
    assert j == {"advisory": exp}
    err(api.advisory("A1", "libz", rng, 75, 3, lik=120), 409, "already_exists")
    err(api.advisory("A1", "other", [R(None, None)], 10, 4), 409, "already_exists")
    assert ok(api.get("/advisories/A1", OPS)) == {"advisory": exp}
    j = ok(api.exploited("A1", 9), 200)
    exp["exploited_day"] = 9
    assert j == {"advisory": exp}
    err(api.exploited("A1", 9), 409, "already_exploited")
    err(api.exploited("A1", 10), 409, "already_exploited")
    assert ok(api.get("/advisories/A1", OPS)) == {"advisory": exp}


def test_advisory_without_release_and_publication_opens(api):
    """§7 'The package need not have a release yet.' §9 an exposure opens 'through the advisory's publication'."""
    ok(api.advisory("A0", "nopkg", [R(None, None)], 50, 0), 201)
    ok(api.release("libz", "1.0.0", 1))
    ok(api.release("libz", "2.0.0", 1))
    ok(api.scan("d1", {"libz": "1.0.0"}, 2))
    ok(api.scan("d3", {"libz": "2.0.0"}, 2))
    ok(api.advisory("A1", "libz", [R("1.0.0", "2.0.0")], 50, 6))
    assert api.exposures_all() == [{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "plain", "package": "libz",
                                    "version": "1.0.0", "via": ["libz"], "opened_day": 6, "fix_by": 96,
                                    "exploited": False, "overdue": False, "accepted_until": None}]


# --------------------------------------------------------------- scans ---
def test_scan_replaces_and_orders(api):
    """§8 'The list replaces everything the deployment runs; an empty list means it runs nothing.'
    'packages is in package order. last_scan_day is null before the first scan.'"""
    for p in ["zz", "aa", "m1", "m-1", "m"]:
        ok(api.release(p, "1.0.0", 0))
    d = ok(api.get("/deployments/d1", T1))["deployment"]
    assert d == {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3],
                 "packages": [], "last_scan_day": None}
    j = ok(api.scan("d1", [{"package": p, "version": "1.0.0"} for p in ["zz", "aa", "m1", "m-1", "m"]], 4), 200)
    exp = [{"ecosystem": "plain", "package": p, "version": "1.0.0"} for p in ["aa", "m", "m-1", "m1", "zz"]]
    assert j["deployment"]["packages"] == exp and j["deployment"]["last_scan_day"] == 4
    assert ok(api.get("/deployments/d1", OPS))["deployment"]["packages"] == exp
    ok(api.scan("d1", {"aa": "1.0.0"}, 5))
    assert ok(api.get("/deployments/d1", OPS))["deployment"]["packages"] == [{"ecosystem": "plain", "package": "aa", "version": "1.0.0"}]
    ok(api.scan("d1", [], 9))
    d = ok(api.get("/deployments/d1", OPS))["deployment"]
    assert d["packages"] == [] and d["last_scan_day"] == 9


def test_scan_unknown_release_applies_nothing(api):
    """§8 'A package and version that have not been released is 409 unknown_release.'"""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("liba", "1.0.0", 0))
    ok(api.advisory("A1", "libz", [R(None, None)], 50, 0))
    ok(api.scan("d1", {"liba": "1.0.0"}, 1))
    err(api.scan("d1", {"libz": "1.0.0", "libq": "1.0.0"}, 2), 409, "unknown_release")
    err(api.scan("d1", {"libz": "1.0.1"}, 2), 409, "unknown_release")
    d = ok(api.get("/deployments/d1", OPS))["deployment"]
    assert d["packages"] == [{"ecosystem": "plain", "package": "liba", "version": "1.0.0"}] and d["last_scan_day"] == 1
    assert api.exposures_all() == []


def test_unchanged_scan_updates_last_scan_day(api):
    """§8 last_scan_day is the day of the latest scan (A18)."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 4))
    assert ok(api.scan("d1", {"libz": "1.0.0"}, 9))["deployment"]["last_scan_day"] == 9


def test_nothing_but_scan_changes_runs(api):
    """§1 rule 1 'What a deployment runs is what its latest scan reported. Nothing else changes it.'
    §10 'A plan changes nothing a deployment runs.'"""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 95, 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))
    before = ok(api.get("/deployments/d1", OPS))["deployment"]["packages"]
    p = ok(api.plan(0, 5), 201)["plan"]
    assert {"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "2.0.0"} in p["upgrades"]
    ok(api.exploited("A1", 1))
    ok(api.release("libz", "3.0.0", 1))
    ok(api.change("d1", 1, criticality=4))
    ok(api.post("/tokens", OPS, {"team_id": "t1", "token": "zz-t1", "day": 1}))
    assert ok(api.get("/deployments/d1", OPS))["deployment"]["packages"] == before
    assert len(api.exposures_all()) == 1


# ------------------------------------------------------------- changes ---
def test_change_record_and_partial(api):
    """§8 change carries day and at least one of criticality and windows; record has new values."""
    j = ok(api.change("d1", 20, criticality=5, windows=[1, 4]), 200)["deployment"]
    assert j["criticality"] == 5 and sorted(j["windows"]) == [1, 4]
    j = ok(api.change("d1", 20, criticality=2), 200)["deployment"]
    assert j["criticality"] == 2 and sorted(j["windows"]) == [1, 4]
    j = ok(api.change("d1", 21, windows=[6]), 200)["deployment"]
    assert j["criticality"] == 2 and j["windows"] == [6]
    d = ok(api.get("/deployments/d1", T1))["deployment"]
    assert d["criticality"] == 2 and d["windows"] == [6] and d["team_id"] == "t1"


def test_change_weights_windows_and_fix_by(api):
    """§8 'From the change's day on, the deployment has the new values: its record, its weights (§11) and the plans
    asked for after the change (§10) use them. A change does not move the fix-by day of an exposure already open.'"""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 50, 0))
    assert api.summary()["risk"] == 3 * 50
    ok(api.change("d1", 2, criticality=5, windows=[2]))
    assert api.summary()["risk"] == 5 * 50
    assert api.exposures_all()[0]["fix_by"] == 90
    assert ok(api.plan(2, 1))["plan"]["upgrades"] == [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "2.0.0"}]
    assert ok(api.plan(3, 1))["plan"]["upgrades"] == []      # 3 was an old window, no longer
    ok(api.change("d1", 7, windows=[0]))
    assert ok(api.plan(7, 1))["plan"]["upgrades"] != []


def test_plan_before_change_same_day_stays(api):
    """§8 plans asked for after the change use new values; an earlier plan's answer is unchanged by replay."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 50, 0))
    r1 = api.plan(3, 1, key="plan-k3")
    assert ok(r1)["plan"]["upgrades"] != []
    ok(api.change("d1", 3, windows=[5]))
    r2 = api.plan(3, 1, key="plan-k3")
    assert r2.status_code == 201 and r2.json() == r1.json()


# ----------------------------------------------------------- exposures ---
@pytest.mark.parametrize("sev,add", [(100, 7), (90, 7), (89, 30), (70, 30), (69, 90), (40, 90), (39, 180), (0, 180)])
def test_fix_by(api, sev, add):
    """§9 'fix_by = opened_day + 7 for severity 90 or more, + 30 for 70 to 89, + 90 for 40 to 69 and + 180 below 40.'"""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 4))
    ok(api.advisory("A1", "libz", [R(None, None)], sev, 4))
    assert api.exposures_all()[0]["fix_by"] == 4 + add


def test_range_boundaries(api):
    """§3 'A version v is inside it when introduced is null or v is at least introduced, and fixed is null or v is
    older than fixed.' Versions compare numerically: 1.10.0 is newer than 1.9.0."""
    vs = ["0.9.9", "1.0.0", "1.9.0", "1.10.0", "2.0.0"]
    for v in vs:
        ok(api.release("p", v, 0))
    deps = [{"deployment_id": "e%d" % i, "team_id": "t1", "criticality": 1, "windows": [0]} for i in range(len(vs))]
    api.reset(world(deps=deps))
    for v in vs:
        ok(api.release("p", v, 0))
    for i, v in enumerate(vs):
        ok(api.scan("e%d" % i, {"p": v}, 0))
    ok(api.advisory("A", "p", [R("1.0.0", "1.10.0")], 10, 1))
    ok(api.advisory("B", "p", [R(None, "1.0.0")], 10, 1))
    ok(api.advisory("C", "p", [R("1.10.0", None)], 10, 1))
    ok(api.advisory("D", "p", [R(None, None)], 10, 1))
    got = {(e["deployment_id"], e["advisory_id"]) for e in api.exposures_all()}
    exp = {("e0", "B"), ("e1", "A"), ("e2", "A"), ("e3", "C"), ("e4", "C")} | {("e%d" % i, "D") for i in range(5)}
    assert got == exp


def test_open_close_reopen_and_version_move(api):
    """§9 'It opens on the day rule 2 starts to hold ... and closes on the day it stops holding. An exposure that
    closes and later holds again is a new exposure.' 'version is the version the deployment runs.'"""
    for v in ["1.0.0", "1.1.0", "1.5.0", "2.0.0"]:
        ok(api.release("libz", v, 0))
    ok(api.advisory("A1", "libz", [R("1.0.0", "1.2.0"), R("1.5.0", "2.0.0")], 75, 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 1))
    e = api.exposures_all()
    assert [(x["opened_day"], x["fix_by"], x["version"]) for x in e] == [(1, 31, "1.0.0")]
    ok(api.scan("d1", {"libz": "1.1.0"}, 3))      # still inside: same exposure
    ok(api.scan("d1", {"libz": "1.5.0"}, 4))      # other range of same advisory: still holds
    e = api.exposures_all()
    assert [(x["opened_day"], x["fix_by"], x["version"]) for x in e] == [(1, 31, "1.5.0")]
    ok(api.scan("d1", {"libz": "2.0.0"}, 5))
    assert api.exposures_all() == []
    ok(api.scan("d1", {"libz": "1.1.0"}, 8))
    e = api.exposures_all()
    assert [(x["opened_day"], x["fix_by"]) for x in e] == [(8, 38)]
    ok(api.scan("d1", [], 8))
    ok(api.scan("d1", {"libz": "1.0.0"}, 8))
    assert [(x["opened_day"], x["fix_by"]) for x in api.exposures_all()] == [(8, 38)]
    ok(api.scan("d1", [], 9))
    ok(api.scan("d1", {"libz": "1.0.0"}, 9))
    assert [(x["opened_day"], x["fix_by"]) for x in api.exposures_all()] == [(9, 39)]


def test_overlapping_ranges_one_exposure(api):
    """§9 'An exposure is one deployment exposed to one advisory.'"""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, None), R("1.0.0", "2.0.0"), R("1.0.0", "2.0.0")], 50, 0))
    assert len(api.exposures_all()) == 1
    assert api.summary()["open_exposures"] == 1


def test_exploited_and_overdue_flags(api):
    """§9 'exploited is true once the advisory has an exploited_day.' 'overdue is true when the highest accepted day
    is greater than fix_by.' §11 weight and summary counts."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))          # crit 3
    ok(api.advisory("A1", "libz", [R(None, None)], 90, 0))   # fix_by 7
    s = api.summary()
    assert s == {"day": 0, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 270}
    ok(api.release("other", "1.0.0", 7))
    e = api.exposures_all()[0]
    assert e["overdue"] is False and e["exploited"] is False
    assert api.summary()["risk"] == 270
    ok(api.release("other", "1.0.1", 8))
    e = api.exposures_all()[0]
    assert e["overdue"] is True
    assert api.summary() == {"day": 8, "open_exposures": 1, "overdue": 1, "exploited_open": 0, "risk": 270 * 5}
    ok(api.exploited("A1", 8))
    assert api.exposures_all()[0]["exploited"] is True
    assert api.summary() == {"day": 8, "open_exposures": 1, "overdue": 1, "exploited_open": 1, "risk": 270 * 50}
    ok(api.scan("d3", {"libz": "1.0.0"}, 9))           # opened later, already exploited
    e = [x for x in api.exposures_all() if x["deployment_id"] == "d3"][0]
    assert e["exploited"] is True and e["overdue"] is False and e["fix_by"] == 16
    assert api.summary()["risk"] == 270 * 50 + 5 * 90 * 10


def test_severity_zero_weight(api):
    """§11 weight is a product with severity; severity 0 weighs 0 but is still an open exposure."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, None)], 0, 0))
    assert api.summary() == {"day": 0, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 0}


def _id_world():
    ids = ["d1", "d10", "d2", "D1", "d-1", "d.1", "d_1", "d:1", "d1-x", "Z", "a"]
    deps = [{"deployment_id": i, "team_id": "t1" if n % 2 == 0 else "t2", "criticality": 2, "windows": [0]}
            for n, i in enumerate(ids)]
    return ids, deps


def test_exposure_order_and_paging(raw_api):
    """§9 'the open exposures in deployment_id order, then advisory_id'; §3 'they compare as strings, character by
    character'; limit/after/has_more."""
    api = raw_api
    ids, deps = _id_world()
    api.reset(world(deps=deps))
    ok(api.release("p", "1.0.0", 0))
    for i in ids:
        ok(api.scan(i, {"p": "1.0.0"}, 0))
    advs = ["A", "a", "A-1", "A1", "A.1", "B"]
    for a in advs:
        ok(api.advisory(a, "p", [R(None, None)], 10, 0))
    exp = [(d, a) for d in sorted(ids) for a in sorted(advs)]
    full = ok(api.get("/exposures", OPS, params={"limit": 500}))
    assert [(e["deployment_id"], e["advisory_id"]) for e in full["exposures"]] == exp
    assert full["has_more"] is False
    for lim in (1, 2, 3, 7, 66):
        got = [(e["deployment_id"], e["advisory_id"]) for e in api.exposures_all(limit=lim)]
        assert got == exp, lim
    r = ok(api.get("/exposures", OPS, params={"limit": len(exp)}))
    assert r["has_more"] is False and len(r["exposures"]) == len(exp)
    r = ok(api.get("/exposures", OPS, params={"limit": len(exp) - 1}))
    assert r["has_more"] is True
    # default limit 100 > 66: all
    r = ok(api.get("/exposures", OPS))
    assert len(r["exposures"]) == 66 and r["has_more"] is False
    # after at a pair that does not exist
    r = ok(api.get("/exposures", OPS, params={"after": "d1/A0", "limit": 500}))
    assert [(e["deployment_id"], e["advisory_id"]) for e in r["exposures"]] == [x for x in exp if x > ("d1", "A0")]
    r = ok(api.get("/exposures", OPS, params={"after": "d1/B", "limit": 500}))
    assert [(e["deployment_id"], e["advisory_id"]) for e in r["exposures"]] == [x for x in exp if x > ("d1", "B")]
    # team view and deployment filter
    t1 = {d["deployment_id"] for d in deps if d["team_id"] == "t1"}
    got = [(e["deployment_id"], e["advisory_id"]) for e in api.exposures_all(token=T1, limit=5)]
    assert got == [x for x in exp if x[0] in t1]
    got = [(e["deployment_id"], e["advisory_id"]) for e in api.exposures_all(token=OPS, deployment_id="d1-x")]
    assert got == [x for x in exp if x[0] == "d1-x"]
    err(api.get("/exposures", T1, params={"deployment_id": "d10"}), 404, "not_found")


def test_paging_while_state_changes(raw_api):
    """§9 'after ... the list continues with the exposures that sort after it': a cursor is a position, not a
    snapshot; exposures opened after the cursor appear, ones before it do not."""
    api = raw_api
    deps = [{"deployment_id": "p%d" % i, "team_id": "t1", "criticality": 1, "windows": [0]} for i in range(6)]
    api.reset(world(deps=deps))
    ok(api.release("q", "1.0.0", 0))
    for i in (1, 2, 4):
        ok(api.scan("p%d" % i, {"q": "1.0.0"}, 0))
    ok(api.advisory("A", "q", [{"introduced": None, "fixed": None}], 10, 0))
    first = ok(api.get("/exposures", OPS, params={"limit": 2}))
    assert [e["deployment_id"] for e in first["exposures"]] == ["p1", "p2"] and first["has_more"] is True
    ok(api.scan("p0", {"q": "1.0.0"}, 1))     # before the cursor
    ok(api.scan("p3", {"q": "1.0.0"}, 1))     # after the cursor
    ok(api.scan("p4", [], 1))                 # after the cursor, closed
    rest = ok(api.get("/exposures", OPS, params={"limit": 2, "after": "p2/A"}))
    assert [e["deployment_id"] for e in rest["exposures"]] == ["p3"] and rest["has_more"] is False


def test_default_limit_100(raw_api):
    """§9 'limit (1 to 500, default 100)'."""
    api = raw_api
    deps = [{"deployment_id": "x%03d" % i, "team_id": "t1", "criticality": 1, "windows": [0]} for i in range(30)]
    api.reset(world(deps=deps))
    ok(api.release("p", "1.0.0", 0))
    for d in deps:
        ok(api.scan(d["deployment_id"], {"p": "1.0.0"}, 0))
    for a in range(5):
        ok(api.advisory("A%d" % a, "p", [R(None, None)], 10, 0))
    r = ok(api.get("/exposures", OPS))
    assert len(r["exposures"]) == 100 and r["has_more"] is True
    r = ok(api.get("/exposures", OPS, params={"limit": 500}))
    assert len(r["exposures"]) == 150 and r["has_more"] is False


def test_deployment_filter_empty(api):
    """§9 deployment_id filter on a known deployment with no exposures returns an empty list."""
    assert ok(api.get("/exposures", OPS, params={"deployment_id": "d2"})) == {"exposures": [], "has_more": False}
    assert ok(api.get("/exposures", T1, params={"deployment_id": "d2"})) == {"exposures": [], "has_more": False}


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 501}, {"limit": -1}, {"limit": "abc"},
                                    {"limit": "1.5"}, {"limit": ""}, {"limit": ["5", "6"]}, {"after": "d1"}, {"after": "d1/a/b"}, {"after": "/A1"},
                                    {"after": "d1/"}, {"after": "d 1/A1"}, {"after": "d1/" + "a" * 65}])
def test_exposure_query_validation(api, params):
    """§9 'A limit outside its range or an after that is not two ids joined by / is 422 validation_failed.'"""
    err(api.get("/exposures", OPS, params=params), 422, "validation_failed")


def test_limit_bounds_ok(api):
    """§9 limit 1 and 500 accepted."""
    ok(api.get("/exposures", OPS, params={"limit": 1}))
    ok(api.get("/exposures", OPS, params={"limit": 500}))


# --------------------------------------------------------------- plans ---
def _plan_world(api):
    deps = [
        {"deployment_id": "w0", "team_id": "t1", "criticality": 5, "windows": [0]},
        {"deployment_id": "w1", "team_id": "t1", "criticality": 4, "windows": [1]},
        {"deployment_id": "wall", "team_id": "t2", "criticality": 1, "windows": list(range(7))},
    ]
    api.reset(world(deps=deps))
    m = Model(world(deps=deps))

    def do(fn, *a, **k):
        ok(getattr(api, fn)(*a, **k))
        getattr(m, fn)(*a, **k)
    return m, do


def test_plan_shape_and_one_per_day(api):
    """§10 response shape; 'There is one plan per day: asking for a plan for a day that already has one is
    409 already_planned.'"""
    j = ok(api.plan(7, 12), 201)
    assert j == {"plan": {"day": 7, "slots": 12, "upgrades": []}}
    err(api.plan(7, 12), 409, "already_planned")
    err(api.plan(7, 3), 409, "already_planned")
    ok(api.release("libz", "1.0.0", 7))
    err(api.plan(7, 3), 409, "already_planned")
    ok(api.plan(8, 3), 201)


def test_plan_windows_mod_7(raw_api):
    """§3 'A day d is in a deployment's windows when d mod 7 is one of its windows.' §1 rule 3."""
    api = raw_api
    m, do = _plan_world(api)
    do("release", "p", "1.0.0", 0)
    do("release", "p", "2.0.0", 0)
    for d in ("w0", "w1", "wall"):
        do("scan", d, {"p": "1.0.0"}, 0)
    do("advisory", "A", "p", [R(None, "2.0.0")], 50, 0)
    for day in (0, 1, 6, 7, 8, 13, 14, 15):
        p = ok(api.plan(day, 10), 201)["plan"]
        got = {u["deployment_id"] for u in p["upgrades"]}
        exp = {d for d in ("w0", "w1", "wall") if day % 7 in m.deps[d]["windows"]}
        assert got == exp, (day, p)
        assert not m.check_plan(day, 10, p["upgrades"])


def test_plan_rules_versions(raw_api):
    """§1 rule 3 'only packages the deployment runs, and only to a released version newer than the one it runs';
    §10 'An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's version.' Rule 4."""
    api = raw_api
    m, do = _plan_world(api)
    for v in ["1.9.0", "1.10.0", "0.1.0", "2.0.0"]:
        do("release", "p", v, 0)
    do("release", "q", "1.0.0", 0)
    do("scan", "wall", {"p": "1.9.0", "q": "1.0.0"}, 0)
    do("advisory", "A", "p", [R(None, "1.10.0")], 50, 0)
    do("advisory", "Q", "q", [R(None, None)], 99, 0)            # nothing closes Q
    do("advisory", "N", "never", [R(None, None)], 99, 0)
    p = ok(api.plan(2, 5))["plan"]
    assert not m.check_plan(2, 5, p["upgrades"]), m.check_plan(2, 5, p["upgrades"])
    assert len([u for u in p["upgrades"] if u["package"] == "p"]) == 1
    up = [u for u in p["upgrades"] if u["package"] == "p"][0]
    assert up["version"] in ("1.10.0", "2.0.0")


def test_plan_fills_slots_rule4(raw_api):
    """§1 rule 4 'A plan makes fewer than slots upgrades only when no further upgrade allowed by 3 would close an
    open exposure.' Slots exactly, one less, one more than the closable pairs."""
    api = raw_api
    deps = [{"deployment_id": "x%d" % i, "team_id": "t1", "criticality": 1 + i % 5, "windows": [i % 2]}
            for i in range(10)]
    api.reset(world(deps=deps))
    m = Model(world(deps=deps))
    for p in ("a", "b"):
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            ok(api.release(p, v, 0)); m.release(p, v, 0)
    for d in deps:
        ok(api.scan(d["deployment_id"], {"a": "1.0.0", "b": "1.0.0"}, 0))
        m.scan(d["deployment_id"], {"a": "1.0.0", "b": "1.0.0"}, 0)
    for aid, p, f in (("A1", "a", "1.1.0"), ("A2", "a", "1.2.0"), ("B1", "b", "1.2.0")):
        ok(api.advisory(aid, p, [R(None, f)], 60, 0)); m.advisory(aid, p, [R(None, f)], 60, 0)
    # days with day mod 7 in {0, 1}: 5 deployments in window x 2 packages = 10 closable pairs
    for day, slots in ((0, 10), (1, 9), (7, 11), (8, 1), (14, 0), (15, 1000)):
        p = ok(api.plan(day, slots))["plan"]
        assert not m.check_plan(day, slots, p["upgrades"]), m.check_plan(day, slots, p["upgrades"])
        assert len(p["upgrades"]) == min(slots, 10)


def test_plan_fewer_when_nothing_closes(raw_api):
    """§1 rule 4: fewer than slots is allowed when no allowed upgrade would close an exposure."""
    api = raw_api
    m, do = _plan_world(api)
    do("release", "p", "1.0.0", 0)
    do("release", "p", "1.5.0", 0)
    do("scan", "wall", {"p": "1.0.0"}, 0)
    do("advisory", "A", "p", [R(None, "2.0.0")], 50, 0)          # 2.0.0 not released
    p = ok(api.plan(0, 3))["plan"]
    assert not m.check_plan(0, 3, p["upgrades"])
    do("release", "p", "2.0.0", 1)
    p = ok(api.plan(1, 3))["plan"]
    assert p["upgrades"] == [{"deployment_id": "wall", "ecosystem": "plain", "package": "p", "version": "2.0.0"}] or \
        not m.check_plan(1, 3, p["upgrades"])
    assert any(u["deployment_id"] == "wall" and u["package"] == "p" for u in p["upgrades"])


def test_carried_out_plan_closes(raw_api):
    """§10 'Each deployment's team carries out the plan's upgrades for it on the plan's day, and the scanner reports
    the result.' Exposures closed by the scan close on that day."""
    api = raw_api
    m, do = _plan_world(api)
    do("release", "p", "1.0.0", 0)
    do("release", "p", "2.0.0", 0)
    do("scan", "wall", {"p": "1.0.0"}, 0)
    do("advisory", "A", "p", [R(None, "2.0.0")], 50, 0)
    p = ok(api.plan(3, 1))["plan"]
    for u in p["upgrades"]:
        runs = dict(m.runs[u["deployment_id"]])
        runs[u["package"]] = u["version"]
        do("scan", u["deployment_id"], runs, 3)
    assert api.exposures_all() == m.exposures() == []
    assert api.summary() == m.summary()
