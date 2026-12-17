"""Stage-2 "Yanked releases" and "Freezes": the endpoints, their refusals, check order, retries and effect."""
import pytest

from lib import FEED, OPS, SCAN, T1, T2, err, new_key, ok

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


# ------------------------------------------------------------------ yanks ---
def test_yank_answer_names_release_as_released(api):
    """"POST /yanks ... -> 200 {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}}"
    "the answer names that release as it was released." (Q1)"""
    ok(api.release("libz", "2.0", 0, eco="heron"))
    assert ok(api.yank("libz", "2.0.0", 9, eco="heron"), 200) == \
        {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}}
    ok(api.release("libz", "1.0.0", 9))
    assert ok(api.yank("libz", "1.0.0", 9), 200) == \
        {"yank": {"ecosystem": "plain", "package": "libz", "version": "1.0.0", "day": 9}}
    ok(api.release("w", "1.0.0+b.1", 9, eco="wren"))
    assert ok(api.yank("w", "1.0.0", 10, eco="wren"))["yank"]["version"] == "1.0.0+b.1"
    assert api.summary()["day"] == 10


def test_yank_refusals(api):
    """"A version that has not been released is 409 unknown_release; a release already yanked is 409
    already_yanked." Q9/B18: never-released package or ecosystem -> unknown_release."""
    ok(api.release("libz", "2.0", 0, eco="heron"))
    err(api.yank("libz", "2.1", 1, eco="heron"), 409, "unknown_release")
    err(api.yank("libz", "2.0", 1, eco="crane"), 409, "unknown_release")
    err(api.yank("libz", "2.0", 1), 422, "validation_failed")           # not a plain version
    err(api.yank("libz", "2.0.0", 1), 409, "unknown_release")           # a plain version, never released in plain
    err(api.yank("nopkg", "1.0", 1, eco="heron"), 409, "unknown_release")
    ok(api.yank("libz", "2.0", 1, eco="heron"), 200)
    err(api.yank("libz", "2.0", 1, eco="heron"), 409, "already_yanked")
    err(api.yank("libz", "2.0.0.0", 2, eco="heron"), 409, "already_yanked")    # same version, other text
    assert api.summary()["day"] == 1          # refusals do not raise the day (§3)


@pytest.mark.parametrize("body", [
    {"package": "libz", "version": "1.0.0"},
    {"package": "libz", "day": 1},
    {"version": "1.0.0", "day": 1},
    {"package": "libz", "version": "1.0.0", "day": 1, "x": 1},
    {"package": "libz", "version": "1.0.0", "day": -1},
    {"package": "libz", "version": "1.0.0", "day": 1.0},
    {"package": "Libz", "version": "1.0.0", "day": 1},
    {"package": "libz", "version": 1, "day": 1},
    {"package": "libz", "version": "1.0.0", "day": 1, "ecosystem": "npm"},
    {"package": "libz", "version": "1.0", "day": 1},
])
def test_yank_body_validation(api, body):
    """§4 "A malformed body, a missing field, a wrong type or a value out of range is 422 validation_failed. A request
    body ... with a field that is not named for it is 422"."""
    ok(api.release("libz", "1.0.0", 0))
    err(api.post("/yanks", FEED, body), 422, "validation_failed")


def test_yank_auth(api):
    """§5: the feed publishes; "A token that is known but not allowed to make the call is 403 forbidden.\""""
    ok(api.release("libz", "1.0.0", 0))
    b = {"package": "libz", "version": "1.0.0", "day": 1}
    err(api.post("/yanks", None, b), 401, "unauthenticated")
    err(api.post("/yanks", "nope-tok", b), 401, "unauthenticated")
    for t in (SCAN, OPS, T1):
        err(api.post("/yanks", t, b), 403, "forbidden")
    # 403 is before the body
    err(api.post("/yanks", OPS, {"x": 1}), 403, "forbidden")
    ok(api.post("/yanks", FEED, b), 200)


def test_yank_check_order(api):
    """§4 order with Q5: body, key, repeated key, stale_time, then unknown_release before already_yanked."""
    ok(api.release("libz", "1.0.0", 5))
    # stale before unknown_release
    err(api.yank("libz", "9.0.0", 4), 409, "stale_time")
    err(api.yank("libz", "1.0.0", 4), 409, "stale_time")
    # body before key
    err(api.post("/yanks", FEED, {"package": "libz"}, key=None), 422, "validation_failed")
    err(api.post("/yanks", FEED, {"package": "libz", "version": "1.0.0", "day": 5}, key=None), 422,
        "validation_failed")
    err(api.post("/yanks", FEED, {"package": "libz", "version": "1.0.0", "day": 5}, key="x" * 201), 422,
        "validation_failed")
    ok(api.post("/yanks", FEED, {"package": "libz", "version": "1.0.0", "day": 5}, key="y" * 200), 200)


def test_yank_retries(api):
    """"A yank takes an Idempotency-Key as in §12.": same key and body returns the first response, also a refusal;
    other body is 409 idempotency_key_reuse; a repeat is recognised before stale_time."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    b = {"package": "libz", "version": "1.0.0", "day": 3}
    r1 = api.post("/yanks", FEED, b, key="yk1")
    assert r1.status_code == 200
    ok(api.release("libz", "3.0.0", 7))
    r2 = api.post("/yanks", FEED, b, key="yk1")
    assert (r2.status_code, r2.json()) == (200, r1.json())
    err(api.post("/yanks", FEED, dict(b, version="2.0.0"), key="yk1"), 409, "idempotency_key_reuse")
    err(api.post("/releases", FEED, {"package": "libz", "version": "4.0.0", "day": 7}, key="yk1"), 409,
        "idempotency_key_reuse")
    # a refusal is remembered too
    b2 = {"package": "libz", "version": "9.0.0", "day": 7}
    err(api.post("/yanks", FEED, b2, key="yk2"), 409, "unknown_release")
    ok(api.release("libz", "9.0.0", 7))
    err(api.post("/yanks", FEED, b2, key="yk2"), 409, "unknown_release")
    ok(api.post("/yanks", FEED, b2, key="yk3"), 200)


def test_no_plan_upgrades_to_yanked(api):
    """"From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released versions that are
    not yanked." With another fixing release, rule 4 requires it to be used; with none, the plan may stay empty."""
    for v in ("1.0", "2.0", "2.1"):
        ok(api.release("libz", v, 0, eco="heron"))
    ok(api.scan("d2", {("heron", "libz"): "1.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0")], 95, 0, eco="heron"))
    ok(api.yank("libz", "2.0.0", 1, eco="heron"))
    p = ok(api.plan(1, 5))["plan"]
    assert [(u["deployment_id"], u["ecosystem"], u["package"]) for u in p["upgrades"]] == [("d2", "heron", "libz")]
    assert p["upgrades"][0]["version"] in ("2.1", "2.1.0", "2.1.0.0", "2.1.0.0.0", "0!2.1")
    ok(api.yank("libz", "2.1", 2, eco="heron"))
    assert ok(api.plan(2, 5))["plan"]["upgrades"] == []
    # a scan may still report a yanked release
    j = ok(api.scan("d2", {("heron", "libz"): "2.1"}, 3), 200)
    assert j["deployment"]["packages"] == [{"ecosystem": "heron", "package": "libz", "version": "2.1"}]
    assert api.exposures_all() == []


def test_yank_does_not_change_stored_plans(api):
    """A plan is answered once; a later yank does not change what was planned (the retry returns it unchanged)."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    ok(api.scan("d2", {"libz": "1.0.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 95, 0))
    r1 = api.post("/plans", OPS, {"day": 1, "slots": 1}, key="pk1")
    assert r1.status_code == 201 and r1.json()["plan"]["upgrades"]
    ok(api.yank("libz", "2.0.0", 1))
    r2 = api.post("/plans", OPS, {"day": 1, "slots": 1}, key="pk1")
    assert (r2.status_code, r2.json()) == (201, r1.json())


# ---------------------------------------------------------------- freezes ---
def test_freeze_answer_and_callers(api):
    """"POST /freezes team (own deployments), ops ... -> 201 {"freeze": {...}}"; another team's deployment is 404 to
    a team; feed and scanner are 403."""
    b = {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}
    assert ok(api.post("/freezes", OPS, b), 201) == {"freeze": b}
    assert ok(api.post("/freezes", T1, dict(b, deployment_id="d2")), 201) == {"freeze": dict(b, deployment_id="d2")}
    err(api.post("/freezes", T2, b), 404, "not_found")
    err(api.post("/freezes", T1, dict(b, deployment_id="d3")), 404, "not_found")
    err(api.post("/freezes", OPS, dict(b, deployment_id="nope")), 404, "not_found")
    err(api.post("/freezes", T1, dict(b, deployment_id="nope")), 404, "not_found")
    for t in (FEED, SCAN):
        err(api.post("/freezes", t, b), 403, "forbidden")
    err(api.post("/freezes", None, b), 401, "unauthenticated")
    err(api.post("/freezes", "nope-tok", b), 401, "unauthenticated")
    assert api.summary()["day"] == 10


@pytest.mark.parametrize("body", [
    {"deployment_id": "d1", "from": 9, "until": 15, "day": 10},       # from < day
    {"deployment_id": "d1", "from": 12, "until": 11, "day": 10},      # until < from
    {"deployment_id": "d1", "from": 12, "until": 15},
    {"deployment_id": "d1", "until": 15, "day": 10},
    {"deployment_id": "d1", "from": 12, "day": 10},
    {"from": 12, "until": 15, "day": 10},
    {"deployment_id": "d1", "from": 12, "until": 15, "day": 10, "x": 1},
    {"deployment_id": "d1", "from": 12.0, "until": 15, "day": 10},
    {"deployment_id": "d1", "from": 12, "until": "15", "day": 10},
    {"deployment_id": "d1", "from": 12, "until": 15, "day": -1},
    {"deployment_id": "d1", "from": True, "until": 15, "day": 0},
    {"deployment_id": 1, "from": 12, "until": 15, "day": 10},
])
def test_freeze_body_validation(api, body):
    """"from is a day, at least day; until is a day, at least from." and §4 body rules -> 422."""
    err(api.post("/freezes", OPS, body), 422, "validation_failed")
    err(api.post("/freezes", T1, body), 422, "validation_failed")


def test_freeze_bounds_inclusive_and_large(api):
    """"from is a day, at least day; until is a day, at least from." Equal is allowed; R8: no upper bound on days."""
    ok(api.freeze("d1", 10, 10, 10), 201)
    ok(api.freeze("d1", 10, 2 ** 62, 10), 201)
    ok(api.freeze("d1", 2 ** 63, 2 ** 64, 10), 201)
    ok(api.freeze("d1", 11, 12, 10), 201)          # identical ones allowed with new keys (Q9/B13)
    ok(api.freeze("d1", 11, 12, 10), 201)
    assert api.summary()["day"] == 10              # from and until do not move the highest day


def test_freeze_check_order(api):
    """§4 order with Q5: stale_time before the unknown/other team's deployment 404; body before the key."""
    ok(api.freeze("d1", 5, 6, 5))
    err(api.freeze("nope", 5, 6, 4), 409, "stale_time")
    err(api.freeze("d3", 5, 6, 4, token=T1), 409, "stale_time")
    err(api.post("/freezes", OPS, {"deployment_id": "d1", "from": 3, "until": 6, "day": 5}, key=None), 422,
        "validation_failed")
    err(api.post("/freezes", OPS, {"deployment_id": "d1", "from": 5, "until": 6, "day": 5}, key=None), 422,
        "validation_failed")


def test_freeze_retries(api):
    """"A freeze takes an Idempotency-Key as in §12." Keys are scoped to the caller; a remembered 404 (R4/Q5)."""
    b = {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}
    r1 = api.post("/freezes", T1, b, key="fk1")
    assert r1.status_code == 201
    ok(api.release("libz", "1.0.0", 11))
    r2 = api.post("/freezes", T1, b, key="fk1")
    assert (r2.status_code, r2.json()) == (201, r1.json())
    err(api.post("/freezes", T1, dict(b, until=16), key="fk1"), 409, "idempotency_key_reuse")
    # the same key from another caller is that caller's own key
    assert ok(api.post("/freezes", OPS, dict(b, day=11, deployment_id="d3"), key="fk1"), 201)
    # a refusal after the repeated-key step is remembered
    bb = {"deployment_id": "d3", "from": 12, "until": 15, "day": 11}
    err(api.post("/freezes", T1, bb, key="fk2"), 404, "not_found")
    err(api.post("/freezes", T1, bb, key="fk2"), 404, "not_found")


def test_frozen_deployment_not_upgraded(api):
    """"A deployment is frozen on every day from from to until of each of its freezes. On a day it is frozen, a plan
    has no upgrade of it, whatever its windows (rule 3 of §1)." Not frozen before or after: rule 4 applies again."""
    ok(api.release("libz", "1.0", 0, eco="crane"))
    ok(api.release("libz", "2.0", 0, eco="crane"))
    ok(api.scan("d2", {("crane", "libz"): "1.0"}, 0))          # d2 has every window
    ok(api.advisory("A1", "libz", [R(None, "2.0")], 95, 0, eco="crane"))
    ok(api.freeze("d2", 2, 3, 0, token=T1))
    ok(api.freeze("d2", 5, 5, 0))
    for day, frozen in ((1, False), (2, True), (3, True), (4, False), (5, True), (6, False)):
        p = ok(api.plan(day, 3))["plan"]
        if frozen:
            assert p["upgrades"] == [], (day, p)
        else:
            assert [(u["deployment_id"], u["ecosystem"], u["package"]) for u in p["upgrades"]] == \
                [("d2", "crane", "libz")], (day, p)


def test_freeze_future_and_planned_days(api):
    """Q9/B13 "a freeze does not change plans already stored"; a freeze made later for a day still to be planned
    applies to that day's plan."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    ok(api.scan("d2", {"libz": "1.0.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 95, 0))
    r1 = api.post("/plans", OPS, {"day": 1, "slots": 1}, key="pk1")
    assert r1.json()["plan"]["upgrades"]
    ok(api.freeze("d2", 1, 9, 1))
    r2 = api.post("/plans", OPS, {"day": 1, "slots": 1}, key="pk1")
    assert r2.json() == r1.json()
    assert ok(api.plan(4, 1))["plan"]["upgrades"] == []
    assert ok(api.plan(10, 1))["plan"]["upgrades"] != []


def test_parallel_yanks_and_equal_releases(api):
    """§12 with "the same version": 20 parallel yanks of one release (different keys, spellings) → exactly one 200,
    the rest 409 already_yanked; 20 parallel releases of one version in different spellings → exactly one 201."""
    import concurrent.futures as cf
    ok(api.release("libz", "2.0", 0, eco="heron"))
    spell = ["2.0", "2.0.0", "2.0.0.0", "2", "2.0.0.0.0"]
    with cf.ThreadPoolExecutor(20) as ex:
        rs = list(ex.map(lambda i: api.yank("libz", spell[i % 5], 1, eco="heron"), range(20)))
    assert sorted(r.status_code for r in rs) == [200] + [409] * 19, [r.status_code for r in rs]
    for r in rs:
        if r.status_code == 409:
            assert r.json()["error"]["code"] == "already_yanked"
        else:
            assert r.json()["yank"]["version"] == "2.0"
    cr = ["1.2", "1.2-0", "0:1.2", "1.02", "0:01.2-0"]
    with cf.ThreadPoolExecutor(20) as ex:
        rs = list(ex.map(lambda i: api.release("libq", cr[i % 5], 2, eco="crane"), range(20)))
    assert sorted(r.status_code for r in rs) == [201] + [409] * 19, [r.status_code for r in rs]
    assert all(r.json()["error"]["code"] == "already_released" for r in rs if r.status_code == 409)
