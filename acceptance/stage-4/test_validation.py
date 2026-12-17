"""§3 versions, ranges, names, days; §4 body validation and reset validation."""
import copy

import pytest

from lib import FEED, OPS, SCAN, T1, err, ok, world

BAD_VERSIONS = [
    "1.2", "1.2.3.4", "01.2.3", "1.02.3", "1.2.03", "v1.2.3", " 1.2.3", "1.2.3 ",
    "1.2.3-beta", "1.2.3+b1", "1..3", "-1.2.3", "1234567890.0.0", "0.0.1234567890", "",
    "1.2.3\n", "١.2.3", "１.2.3", "1.2.³", "1.2.x", "+1.2.3", "1.2.3.",
    "1,2,3", "00.0.0",
]
GOOD_VERSIONS = ["0.0.0", "999999999.999999999.999999999", "10.0.0", "1.2.3"]


@pytest.mark.parametrize("v", BAD_VERSIONS)
def test_release_bad_version(api, v):
    """§3 'Any other text where a version is expected is 422 validation_failed.'"""
    err(api.release("libz", v, 0), 422, "validation_failed")


@pytest.mark.parametrize("v", [123, None, ["1.2.3"], {"v": "1.2.3"}, 1.5])
def test_release_version_wrong_type(api, v):
    """§4 'a wrong type ... is 422 validation_failed.'"""
    err(api.release("libz", v, 0), 422, "validation_failed")


@pytest.mark.parametrize("v", GOOD_VERSIONS)
def test_release_good_version(api, v):
    """§3 'three non-negative integers of at most 9 digits each ... (0 itself is allowed)'"""
    j = ok(api.release("libz", v, 0), 201)
    assert j == {"release": {"ecosystem": "plain", "package": "libz", "version": v, "day": 0, "requires": []}}


@pytest.mark.parametrize("v", BAD_VERSIONS[:8] + ["1.2.3\n", "١.2.3"])
def test_scan_and_range_bad_version(api, v):
    """§3 version validation applies wherever a version is expected: scans and ranges."""
    err(api.scan("d1", [{"package": "libz", "version": v}], 0), 422, "validation_failed")
    err(api.advisory("A1", "libz", [{"introduced": v, "fixed": None}], 50, 0), 422, "validation_failed")
    err(api.advisory("A1", "libz", [{"introduced": None, "fixed": v}], 50, 0), 422, "validation_failed")


@pytest.mark.parametrize("name", ["", "A", "Libz", "-lib", "lib_z", "lib.z", "lib z", "l" * 65,
                                  "libz\n", "libé", "ｌ"])
def test_bad_package_name(api, name):
    """§3 'A package name matches ^[a-z0-9][a-z0-9-]{0,63}$.'"""
    err(api.release(name, "1.0.0", 0), 422, "validation_failed")
    err(api.advisory("A1", name, [{"introduced": None, "fixed": "1.0.0"}], 50, 0), 422, "validation_failed")
    err(api.scan("d1", [{"package": name, "version": "1.0.0"}], 0), 422, "validation_failed")


@pytest.mark.parametrize("name", ["a", "0", "a-", "l" * 64, "0-a-9"])
def test_good_package_name(api, name):
    """§3 package name pattern, both ends of the length bound."""
    ok(api.release(name, "1.0.0", 0), 201)


@pytest.mark.parametrize("aid", ["", "a" * 65, "a b", "a/b", "a\n", "é", "a#b", "a?b"])
def test_bad_advisory_id(api, aid):
    """§3 'Ids ... match ^[A-Za-z0-9_.:-]{1,64}$.'"""
    err(api.advisory(aid, "libz", [{"introduced": None, "fixed": "1.0.0"}], 50, 0), 422, "validation_failed")


@pytest.mark.parametrize("aid", ["a" * 64, "A.b:c_d-e", "0", "CVE-2026:1.x"])
def test_good_advisory_id(api, aid):
    """§3 id pattern, both ends of the length bound."""
    ok(api.advisory(aid, "libz", [{"introduced": None, "fixed": "1.0.0"}], 50, 0), 201)


@pytest.mark.parametrize("ranges", [
    [], [{"introduced": "1.0.0", "fixed": "1.0.0"}], [{"introduced": "2.0.0", "fixed": "1.0.0"}],
    [{"introduced": "1.10.0", "fixed": "1.9.0"}],
    [{"introduced": "1.0.0"}], [{"fixed": "1.0.0"}],
    [{"introduced": None, "fixed": None, "extra": 1}],
    [{"introduced": None, "fixed": "1.0.%d" % i} for i in range(11)],
    "x", [["1.0.0", "2.0.0"]], None,
])
def test_bad_ranges(api, ranges):
    """§7 'ranges holds 1 to 10 ranges.' §3 'When both are versions, introduced is older than fixed.'
    §4 missing field / unknown field in a nested object is 422."""
    err(api.advisory("A1", "libz", ranges, 50, 0), 422, "validation_failed")


def test_good_ranges_limits(api):
    """§7 ranges 1 and 10; §3 null bounds allowed."""
    ok(api.advisory("A1", "libz", [{"introduced": None, "fixed": None}], 50, 0), 201)
    ok(api.advisory("A2", "libz", [{"introduced": "1.0.%d" % i, "fixed": "1.0.%d" % (i + 1)}
                                    for i in range(10)], 50, 0), 201)


@pytest.mark.parametrize("field,val", [
    ("severity", -1), ("severity", 101), ("severity", 50.5), ("severity", "50"), ("severity", True),
    ("likelihood", -1), ("likelihood", 1001), ("likelihood", 1.5), ("likelihood", None),
    ("day", -1), ("day", "3"), ("day", 2.5), ("day", None), ("day", True),
])
def test_advisory_bad_numbers(api, field, val):
    """§7 'severity is an integer from 0 to 100 and likelihood an integer from 0 to 1,000'; §3 day."""
    b = {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": None, "fixed": "1.0.0"}],
         "severity": 50, "likelihood": 100, "day": 0}
    b[field] = val
    err(api.post("/advisories", FEED, b), 422, "validation_failed")


def test_advisory_number_limits(api):
    """§7 bounds are inclusive."""
    for i, (s, l) in enumerate([(0, 0), (100, 1000)]):
        ok(api.advisory("A%d" % i, "libz", [{"introduced": None, "fixed": "1.0.0"}], s, 0, lik=l), 201)


@pytest.mark.parametrize("path,token,body", [
    ("/releases", FEED, {"package": "libz", "version": "1.0.0"}),
    ("/releases", FEED, {"package": "libz", "day": 0}),
    ("/releases", FEED, {"package": "libz", "version": "1.0.0", "day": 0, "x": 1}),
    ("/advisories", FEED, {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                          "severity": 5, "day": 0}),
    ("/advisories", FEED, {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                          "severity": 5, "likelihood": 5, "day": 0, "published_day": 0}),
    ("/deployments/d1/scans", SCAN, {"day": 0}),
    ("/deployments/d1/scans", SCAN, {"packages": []}),
    ("/deployments/d1/scans", SCAN, {"day": 0, "packages": [], "x": None}),
    ("/deployments/d1/scans", SCAN, {"day": 0, "packages": [{"package": "libz", "version": "1.0.0", "x": 1}]}),
    ("/deployments/d1/scans", SCAN, {"day": 0, "packages": [{"package": "libz"}]}),
    ("/deployments/d1/scans", SCAN, {"day": 0, "packages": {"libz": "1.0.0"}}),
    ("/deployments/d1/changes", OPS, {"day": 0}),
    ("/deployments/d1/changes", OPS, {"day": 0, "criticality": 0}),
    ("/deployments/d1/changes", OPS, {"day": 0, "criticality": 6}),
    ("/deployments/d1/changes", OPS, {"day": 0, "criticality": 2.5}),
    ("/deployments/d1/changes", OPS, {"day": 0, "windows": []}),
    ("/deployments/d1/changes", OPS, {"day": 0, "windows": [7]}),
    ("/deployments/d1/changes", OPS, {"day": 0, "windows": [-1]}),
    ("/deployments/d1/changes", OPS, {"day": 0, "windows": [1, 1]}),
    ("/deployments/d1/changes", OPS, {"day": 0, "windows": 1}),
    ("/deployments/d1/changes", OPS, {"day": 0, "criticality": 2, "team_id": "t1"}),
    ("/deployments/d1/changes", OPS, {"criticality": 2}),
    ("/plans", OPS, {"day": 0}),
    ("/plans", OPS, {"slots": 1}),
    ("/plans", OPS, {"day": 0, "slots": -1}),
    ("/plans", OPS, {"day": 0, "slots": 1001}),
    ("/plans", OPS, {"day": 0, "slots": 1.5}),
    ("/plans", OPS, {"day": 0, "slots": 1, "x": 1}),
    ("/advisories/A0/exploited", FEED, {}),
    ("/advisories/A0/exploited", FEED, {"day": 0, "x": 1}),
    ("/tokens", OPS, {"team_id": "t1", "day": 0}),
    ("/tokens", OPS, {"team_id": "t1", "token": "n1", "day": 0, "x": 1}),
    ("/tokens", OPS, {"token": "n1", "day": 0}),
    ("/tokens", OPS, {"team_id": "t1", "token": "", "day": 0}),
    ("/tokens", OPS, {"team_id": "t1", "token": 5, "day": 0}),
])
def test_body_validation(api, path, token, body):
    """§4 'A malformed body, a missing field, a wrong type or a value out of range is 422 validation_failed.
    A request body, or an object inside it, with a field that is not named for it is 422.'
    §8 change needs day and at least one of criticality and windows; §10 slots 0..1000."""
    ok(api.advisory("A0", "libz", [{"introduced": None, "fixed": "1.0.0"}], 50, 0), 201)
    err(api.post(path, token, body), 422, "validation_failed")


@pytest.mark.parametrize("raw", [b"{not json", b"", b"[]", b"null", b"\"x\"", b"5",
                                 b'{"package": "libz", "version": "1.0.0", "day": 0',
                                 b'\xff\xfe'])
def test_malformed_body(api, raw):
    """§4 'A malformed body ... is 422 validation_failed.'"""
    err(api.call("POST", "/releases", FEED, raw=raw), 422, "validation_failed")


def test_plan_slot_limits(api):
    """§10 'slots is an integer from 0 to 1,000.'"""
    j = ok(api.plan(0, 0), 201)
    assert j == {"plan": {"day": 0, "slots": 0, "upgrades": []}}
    j = ok(api.plan(1, 1000), 201)
    assert j["plan"]["slots"] == 1000 and j["plan"]["day"] == 1


def test_scan_duplicate_package(api):
    """§8 'A package listed twice is 422 validation_failed.'"""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "1.1.0", 0))
    err(api.scan("d1", [{"package": "libz", "version": "1.0.0"}, {"package": "libz", "version": "1.1.0"}], 0),
        422, "validation_failed")
    err(api.scan("d1", [{"package": "libz", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], 0),
        422, "validation_failed")


# -------------------------------------------------------------- reset ----
def _bad_worlds():
    w = world()
    out = []

    def mut(f):
        x = copy.deepcopy(w)
        f(x)
        out.append(x)
    mut(lambda x: x["teams"].append({"team_id": "t1", "token": "zz"}))           # dup team id
    mut(lambda x: x["teams"].append({"team_id": "t9", "token": "team1-tok"}))    # dup token
    mut(lambda x: x["teams"].append({"team_id": "t9", "token": "feed-tok"}))     # token = feed token
    mut(lambda x: x.update(ops_token="scan-tok"))                                # ops = scanner token
    mut(lambda x: x["teams"].append({"team_id": "", "token": "zz"}))
    mut(lambda x: x["teams"].append({"team_id": "t9", "token": ""}))
    mut(lambda x: x["teams"].append({"team_id": "t 9", "token": "zz"}))
    mut(lambda x: x["teams"].append({"team_id": "t9", "token": "zz", "x": 1}))
    mut(lambda x: x["deployments"][0].update(criticality=0))
    mut(lambda x: x["deployments"][0].update(criticality=6))
    mut(lambda x: x["deployments"][0].update(criticality="3"))
    mut(lambda x: x["deployments"][0].update(criticality=3.5))
    mut(lambda x: x["deployments"][0].update(windows=3))
    mut(lambda x: x["deployments"][0].update(windows=[]))
    mut(lambda x: x["deployments"][0].update(windows=[7]))
    mut(lambda x: x["deployments"][0].update(windows=[2, 2]))
    mut(lambda x: x["deployments"][0].update(team_id="nope"))
    mut(lambda x: x["deployments"][0].update(deployment_id="d2"))                 # dup deployment id
    mut(lambda x: x["deployments"][0].update(deployment_id="d/1"))
    mut(lambda x: x["deployments"][0].update(extra=1))
    mut(lambda x: x["deployments"][0].pop("windows"))
    mut(lambda x: x.pop("feed_token"))
    mut(lambda x: x.update(scanner_token=""))
    mut(lambda x: x.update(extra=1))
    mut(lambda x: x.update(teams={}))
    return out


@pytest.mark.parametrize("bad", _bad_worlds())
def test_reset_invalid_changes_nothing(api, bad):
    """§4 'An invalid body is 422 validation_failed and changes nothing.' 'Ids and tokens are unique
    non-empty strings. criticality is an integer from 1 to 5. windows is a non-empty list of distinct
    integers from 0 to 6. Every deployment's team_id is a listed team.'"""
    ok(api.release("libz", "1.0.0", 3))
    err(api.post("/_test/reset", None, bad, key=None), 422, "validation_failed")
    # old state still in force: the release exists and day 3 is still the highest day
    err(api.release("libz", "1.0.0", 3), 409, "already_released")
    err(api.release("libz", "2.0.0", 2), 409, "stale_time")
    assert ok(api.get("/deployments/d1", T1))["deployment"]["criticality"] == 3


def test_reset_malformed(api):
    """§4 reset: invalid body is 422."""
    err(api.call("POST", "/_test/reset", None, raw=b"{nope", key=None), 422, "validation_failed")


def test_reset_clears_state(api):
    """§4 'After a reset the highest accepted day is 0 and there are no releases, advisories, scans or plans.'"""
    ok(api.release("libz", "1.0.0", 5))
    ok(api.advisory("A1", "libz", [{"introduced": None, "fixed": None}], 50, 5))
    ok(api.scan("d1", {"libz": "1.0.0"}, 5))
    ok(api.plan(5, 1))
    api.reset(world())
    assert api.summary() == {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    ok(api.release("libz", "1.0.0", 0), 201)
    err(api.get("/advisories/A1", OPS), 404, "not_found")
    d = ok(api.get("/deployments/d1", OPS))["deployment"]
    assert d["packages"] == [] and d["last_scan_day"] is None
    ok(api.plan(5, 1), 201)


def test_health(raw_api):
    """§4 'GET /health returns 200 once the service is ready.'"""
    assert raw_api.get("/health").status_code == 200


def test_reset_clears_keys_and_token_history(api):
    """§4 reset 'replaces all state' (R9: also idempotency records and token history)."""
    ok(api.release("libz", "1.0.0", 0, key="rk"))
    ok(api.post("/tokens", OPS, {"team_id": "t1", "token": "old-t1", "day": 0}))
    api.reset(world())
    ok(api.release("libz", "2.0.0", 0, key="rk"), 201)
    ok(api.post("/tokens", OPS, {"team_id": "t2", "token": "old-t1", "day": 0}), 200)


DAY_BODIES = [
    ("/releases", FEED, {"package": "libz", "version": "1.0.0"}),
    ("/advisories", FEED, {"advisory_id": "A9", "package": "libz", "ranges": [{"introduced": None, "fixed": None}],
                           "severity": 1, "likelihood": 1}),
    ("/advisories/A0/exploited", FEED, {}),
    ("/deployments/d1/scans", SCAN, {"packages": []}),
    ("/deployments/d1/changes", OPS, {"criticality": 2}),
    ("/tokens", OPS, {"team_id": "t1", "token": "nt-9"}),
    ("/plans", OPS, {"slots": 1}),
]


@pytest.mark.parametrize("ep", DAY_BODIES, ids=[e[0] for e in DAY_BODIES])
@pytest.mark.parametrize("day", [-1, "1", 1.5, True, None, [1]])
def test_bad_day_each_endpoint(api, ep, day):
    """§3 'Every request that changes state carries day, an integer 0 or more.' (R7: JSON integers only)"""
    ok(api.advisory("A0", "libz", [{"introduced": None, "fixed": "1.0.0"}], 50, 0), 201)
    path, tok, body = ep
    b = dict(body, day=day)
    err(api.post(path, tok, b), 422, "validation_failed")
