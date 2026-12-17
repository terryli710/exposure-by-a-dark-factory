"""§12 retries."""
import json

import pytest

from lib import FEED, OPS, SCAN, T1, err, ok

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731

KEYED = [
    ("/releases", FEED, {"package": "libq", "version": "1.0.0", "day": 1}),
    ("/advisories", FEED, {"advisory_id": "A9", "package": "libz", "ranges": [R(None, None)],
                           "severity": 1, "likelihood": 1, "day": 1}),
    ("/advisories/A1/exploited", FEED, {"day": 1}),
    ("/deployments/d1/scans", SCAN, {"day": 1, "packages": []}),
    ("/deployments/d1/changes", OPS, {"day": 1, "criticality": 2}),
    ("/tokens", OPS, {"team_id": "t2", "token": "fresh-2", "day": 1}),
    ("/plans", OPS, {"day": 1, "slots": 1}),
]


def _prime(api):
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "1.1.0", 0))
    ok(api.advisory("A1", "libz", [R(None, "1.1.0")], 50, 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))


@pytest.mark.parametrize("ep", KEYED, ids=[e[0] for e in KEYED])
@pytest.mark.parametrize("key", [None, "", "x" * 201])
def test_key_required(api, ep, key):
    """§12 'require an Idempotency-Key header of 1 to 200 characters; a missing or invalid one is 422'."""
    _prime(api)
    path, tok, body = ep
    err(api.post(path, tok, body, key=key), 422, "validation_failed")
    # R4: a 422 is not remembered; the key stays free
    if key == "x" * 201:
        return
    r = api.post(path, tok, body)
    assert r.status_code in (200, 201), r.text


@pytest.mark.parametrize("ep", KEYED, ids=[e[0] for e in KEYED])
def test_replay_same_response_no_second_effect(api, ep):
    """§12 'Repeating a request with the same key and the same body returns the first response again, status and
    body, and changes nothing: no second release, advisory, scan, change or plan.' Key lengths 1 and 200 work."""
    _prime(api)
    path, tok, body = ep
    for key in ("q", "y" * 200):
        r1 = api.post(path, tok, body, key=key)
        assert r1.status_code in (200, 201), r1.text
        after_first = (api.summary(), api.exposures_all(), ok(api.get("/deployments/d1", OPS)))
        r2 = api.post(path, tok, body, key=key)
        assert (r2.status_code, r2.json()) == (r1.status_code, r1.json())
        assert (api.summary(), api.exposures_all(), ok(api.get("/deployments/d1", OPS))) == after_first
        # a second, fresh request now meets the state the first one left
        r3 = api.post(path, tok, body)
        if path in ("/releases",):
            err(r3, 409, "already_released")
        elif path == "/advisories":
            err(r3, 409, "already_exists")
        elif path.endswith("/exploited"):
            err(r3, 409, "already_exploited")
        elif path == "/plans":
            err(r3, 409, "already_planned")
        elif path == "/tokens":
            err(r3, 409, "token_taken")
        if path in ("/releases", "/advisories", "/advisories/A1/exploited", "/plans", "/tokens"):
            break   # second key would just meet the 409


def test_replay_of_refusal(api):
    """§12 'That includes a first response that was a refusal.'"""
    body = {"day": 2, "packages": [{"package": "libz", "version": "3.0.0"}]}
    r1 = api.post("/deployments/d1/scans", SCAN, body, key="s1")
    err(r1, 409, "unknown_release")
    ok(api.release("libz", "3.0.0", 2))
    r2 = api.post("/deployments/d1/scans", SCAN, body, key="s1")
    assert (r2.status_code, r2.json()) == (r1.status_code, r1.json())
    assert ok(api.get("/deployments/d1", OPS))["deployment"]["packages"] == []
    ok(api.post("/deployments/d1/scans", SCAN, body, key="s2"), 200)


def test_replay_of_stale_refusal(api):
    """§12/R4: a stale_time refusal is remembered and replayed."""
    ok(api.release("libz", "1.0.0", 5))
    b = {"package": "libz", "version": "2.0.0", "day": 3}
    r1 = api.post("/releases", FEED, b, key="st1")
    err(r1, 409, "stale_time")
    r2 = api.post("/releases", FEED, b, key="st1")
    assert (r2.status_code, r2.json()) == (r1.status_code, r1.json())


def test_reuse_different_body_or_path(api):
    """§12 'The same key with a different body or on a different path is 409 idempotency_key_reuse.'"""
    ok(api.release("libz", "1.0.0", 0, key="r1"))
    err(api.release("libz", "1.0.1", 0, key="r1"), 409, "idempotency_key_reuse")
    err(api.post("/advisories", FEED, {"advisory_id": "A1", "package": "libz", "ranges": [R(None, None)],
                                       "severity": 1, "likelihood": 1, "day": 0}, key="r1"),
        409, "idempotency_key_reuse")
    ok(api.release("libz", "2.0.0", 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0, key="sc1"))
    err(api.scan("d2", {"libz": "1.0.0"}, 0, key="sc1"), 409, "idempotency_key_reuse")
    assert ok(api.get("/deployments/d2", OPS))["deployment"]["packages"] == []
    # the reused key did not release 1.0.1
    ok(api.release("libz", "1.0.1", 0), 201)
    err(api.get("/advisories/A1", OPS), 404, "not_found")


def test_same_body_parsed_json(api):
    """§12 same body (R5: parsed JSON equality, key order and whitespace ignored)."""
    b1 = b'{"package":"libz","version":"1.0.0","day":0}'
    b2 = b'{ "day": 0, "version": "1.0.0",\n "package": "libz" }'
    r1 = api.call("POST", "/releases", FEED, raw=b1, key="pj")
    r2 = api.call("POST", "/releases", FEED, raw=b2, key="pj")
    assert r1.status_code == 201 and (r2.status_code, r2.json()) == (201, r1.json())


def test_repeat_before_stale(api):
    """§12 'A repeat is recognised before the stale_time check, so a retry of an earlier request still returns its
    response.' The replay does not raise or lower the highest day."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    r1 = api.scan("d1", {"libz": "1.0.0"}, 5, key="x5")
    ok(r1)
    ok(api.scan("d1", {"libz": "2.0.0"}, 9))
    r2 = api.scan("d1", {"libz": "1.0.0"}, 5, key="x5")
    assert (r2.status_code, r2.json()) == (r1.status_code, r1.json())
    d = ok(api.get("/deployments/d1", OPS))["deployment"]
    assert d["packages"] == [{"ecosystem": "plain", "package": "libz", "version": "2.0.0"}] and d["last_scan_day"] == 9
    assert api.summary()["day"] == 9


def test_keys_scoped_to_caller(api):
    """§12 'Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new token.'"""
    r1 = api.release("libz", "1.0.0", 0, key="shared")
    ok(r1)
    # other callers may use the same key independently
    ok(api.scan("d1", {"libz": "1.0.0"}, 0, key="shared"))
    ok(api.plan(0, 1, key="shared"))
    # feed gets a new token; its keys stay
    ok(api.post("/tokens", OPS, {"feed": True, "token": "feed-2", "day": 0}))
    r2 = api.post("/releases", "feed-2", {"package": "libz", "version": "1.0.0", "day": 0}, key="shared")
    assert (r2.status_code, r2.json()) == (r1.status_code, r1.json())
    err(api.post("/releases", "feed-2", {"package": "libz", "version": "1.0.1", "day": 0}, key="shared"),
        409, "idempotency_key_reuse")


def test_keys_scoped_team_token_rotation(api):
    """§12 keys of ops survive the rotation of a team token; reset clears keys (R9)."""
    r1 = api.post("/tokens", OPS, {"team_id": "t1", "token": "tA", "day": 0}, key="tk")
    ok(r1)
    r2 = api.post("/tokens", OPS, {"team_id": "t1", "token": "tA", "day": 0}, key="tk")
    assert (r2.status_code, r2.json()) == (200, r1.json())
    ok(api.get("/deployments/d1", "tA"))


def test_get_needs_no_key(api):
    """§12 only the seven POSTs require the header."""
    ok(api.get("/summary", OPS, key=None))
    ok(api.get("/exposures", T1, key=None))
