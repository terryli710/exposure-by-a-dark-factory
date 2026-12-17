"""§5 callers and tokens; §4 check order; error shape."""
import http.client
import json
from urllib.parse import urlsplit

import pytest

from lib import BASE, FEED, OPS, SCAN, T1, T2, err, ok

TOKENS = {"feed": FEED, "scanner": SCAN, "ops": OPS, "team": T1}


def _prime(api):
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "1.1.0", 0))
    ok(api.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], 50, 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))


# (method, path, body, allowed callers)
ENDPOINTS = [
    ("POST", "/releases", {"package": "libq", "version": "9.0.0", "day": 1}, {"feed"}),
    ("POST", "/advisories", {"advisory_id": "A9", "package": "libz",
                             "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                             "severity": 1, "likelihood": 1, "day": 1}, {"feed"}),
    ("POST", "/advisories/A1/exploited", {"day": 1}, {"feed"}),
    ("POST", "/deployments/d1/scans", {"day": 1, "packages": []}, {"scanner"}),
    ("GET", "/deployments/d1", None, {"team", "ops"}),
    ("POST", "/deployments/d1/changes", {"day": 1, "criticality": 2}, {"ops"}),
    ("GET", "/exposures", None, {"team", "ops"}),
    ("POST", "/plans", {"day": 1, "slots": 1}, {"ops"}),
    ("POST", "/tokens", {"team_id": "t2", "token": "fresh-1", "day": 1}, {"ops"}),
    ("GET", "/advisories/A1", None, {"ops"}),
    ("GET", "/summary", None, {"ops"}),
]


@pytest.mark.parametrize("ep", ENDPOINTS, ids=[e[0] + e[1] for e in ENDPOINTS])
@pytest.mark.parametrize("caller", list(TOKENS))
def test_caller_matrix(api, ep, caller):
    """§5 table of what each caller may do; 'A token that is known but not allowed to make the call is 403 forbidden.'"""
    method, path, body, allowed = ep
    _prime(api)
    if method == "POST":
        r = api.post(path, TOKENS[caller], body)
    else:
        r = api.get(path, TOKENS[caller])
    if caller in allowed:
        assert r.status_code in (200, 201), (r.status_code, r.text)
    else:
        err(r, 403, "forbidden")


@pytest.mark.parametrize("ep", ENDPOINTS, ids=[e[0] + e[1] for e in ENDPOINTS])
@pytest.mark.parametrize("auth", [None, "Bearer nobody", "Basic b3BzLXRvaw==", OPS,
                                  "bearer-" + OPS, "Bearer " + OPS + "x"])
def test_unauthenticated(api, ep, auth):
    """§5 'Every endpoint except /health and the /_test/ endpoints requires Authorization: Bearer <token>.
    A missing or unknown token is 401 unauthenticated.'"""
    method, path, body, _ = ep
    h = {} if auth is None else {"Authorization": auth}
    if method == "POST":
        r = api.post(path, None, body, headers=h)
    else:
        r = api.get(path, None, headers=h)
    err(r, 401, "unauthenticated")


def _raw_get(path, auth):
    """GET with an Authorization value sent byte for byte (httpx refuses some values)."""
    u = urlsplit(BASE)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
    try:
        c.putrequest("GET", path)
        c.putheader("Authorization", auth)
        c.endheaders()
        r = c.getresponse()
        return r.status, json.loads(r.read() or b"null")
    finally:
        c.close()


@pytest.mark.parametrize("auth", ["Bearer ", "Bearer", "bearer " + OPS, "BEARER " + OPS, "Bearer  " + OPS,
                                  "Bearer\t" + OPS])
def test_bearer_exact(api, auth):
    """§5 'requires Authorization: Bearer <token>. A missing or unknown token is 401 unauthenticated.' with
    ruling R16: 'exactly `Bearer ` followed by the token; anything else -> 401'."""
    assert _raw_get("/summary", "Bearer " + OPS)[0] == 200
    status, body = _raw_get("/summary", auth)
    assert status == 401 and body["error"]["code"] == "unauthenticated", (auth, status, body)


def test_team_sees_only_own_deployment(api):
    """§5 'Another team's deployment is 404 not_found to a team, not 403.'"""
    assert ok(api.get("/deployments/d1", T1))["deployment"]["deployment_id"] == "d1"
    err(api.get("/deployments/d3", T1), 404, "not_found")
    err(api.get("/deployments/d1", T2), 404, "not_found")
    err(api.get("/exposures", T1, params={"deployment_id": "d3"}), 404, "not_found")
    ok(api.get("/deployments/d3", T2))


def test_unknown_path_ids(api):
    """§4 'An unknown id in a path is 404 not_found.'"""
    err(api.get("/deployments/nope", OPS), 404, "not_found")
    err(api.get("/deployments/nope", T1), 404, "not_found")
    err(api.get("/advisories/nope", OPS), 404, "not_found")
    err(api.exploited("nope", 0), 404, "not_found")
    err(api.scan("nope", [], 0), 404, "not_found")
    err(api.change("nope", 0, criticality=2), 404, "not_found")
    err(api.get("/exposures", OPS, params={"deployment_id": "nope"}), 404, "not_found")


# ---------------------------------------------------------- check order ---
def test_order_token_first(api):
    """§4 'checked in this order ... the token, what the caller may do, the ids in the path, the body ...'"""
    r = api.call("POST", "/deployments/nope/scans", "bad", raw=b"{x", key=None)
    err(r, 401, "unauthenticated")


def test_order_forbidden_before_path(api):
    """§4 order: what the caller may do before the ids in the path."""
    err(api.get("/advisories/nope", FEED), 403, "forbidden")
    err(api.get("/advisories/nope", T1), 403, "forbidden")
    err(api.call("POST", "/deployments/nope/scans", FEED, raw=b"{x", key=None), 403, "forbidden")
    err(api.call("POST", "/deployments/d3/changes", T1, raw=b"{x", key=None), 403, "forbidden")
    err(api.call("POST", "/advisories/nope/exploited", SCAN, raw=b"{x", key=None), 403, "forbidden")


def test_order_path_before_body(api):
    """§4 order: the ids in the path before the body."""
    err(api.call("POST", "/deployments/nope/scans", SCAN, raw=b"{x", key=None), 404, "not_found")
    err(api.call("POST", "/advisories/nope/exploited", FEED, raw=b"{x"), 404, "not_found")
    err(api.call("POST", "/deployments/nope/changes", OPS, body={"day": -5}), 404, "not_found")


def test_order_body_before_stale_and_state(api):
    """§4 order: the body before stale_time and before the state."""
    ok(api.release("libz", "1.0.0", 5))
    err(api.post("/releases", FEED, {"package": "libz", "version": "1.0.0", "day": 1, "x": 1}),
        422, "validation_failed")
    err(api.release("libz", "01.0.0", 1), 422, "validation_failed")


def test_order_reuse_before_stale(api):
    """§4 order: a repeated key (§12) before stale_time."""
    ok(api.release("libz", "1.0.0", 5, key="kk1"))
    err(api.release("libz", "2.0.0", 1, key="kk1"), 409, "idempotency_key_reuse")


def test_order_stale_before_state(api):
    """§4 order: stale_time before the state the request needs."""
    ok(api.release("libz", "1.0.0", 5))
    ok(api.advisory("A1", "libz", [{"introduced": None, "fixed": None}], 50, 5))
    ok(api.plan(5, 1))
    ok(api.release("libz", "1.0.1", 20))   # stage 4: a scan is stale only when more than 14 lower
    ok(api.plan(20, 1))
    err(api.release("libz", "1.0.0", 4), 409, "stale_time")
    err(api.advisory("A1", "libz", [{"introduced": None, "fixed": None}], 50, 4), 409, "stale_time")
    err(api.scan("d1", {"libz": "9.9.9"}, 4), 409, "stale_time")
    err(api.plan(4, 1), 409, "stale_time")
    ok(api.exploited("A1", 20))
    err(api.exploited("A1", 4), 409, "stale_time")
    err(api.post("/tokens", OPS, {"team_id": "t2", "token": T1, "day": 4}), 409, "stale_time")


# ------------------------------------------------------------- tokens ----
def test_new_team_token(api):
    """§5 POST /tokens: 'From then on the caller's old token is unknown and the new one acts as that caller.
    The answer does not repeat the token.'"""
    r = api.post("/tokens", OPS, {"team_id": "t1", "token": "t1-new", "day": 12})
    j = ok(r, 200)
    assert j == {"token": {"team_id": "t1", "day": 12}}
    assert "t1-new" not in r.text
    err(api.get("/deployments/d1", T1), 401, "unauthenticated")
    assert ok(api.get("/deployments/d1", "t1-new"))["deployment"]["deployment_id"] == "d1"
    err(api.get("/deployments/d3", "t1-new"), 404, "not_found")
    ok(api.get("/deployments/d3", T2))


def test_token_taken(api):
    """§5 'A token that any caller holds or has held is 409 token_taken.'"""
    for t in (FEED, SCAN, OPS, T1, T2):
        err(api.post("/tokens", OPS, {"team_id": "t1", "token": t, "day": 1}), 409, "token_taken")
    ok(api.post("/tokens", OPS, {"team_id": "t1", "token": "t1-b", "day": 1}), 200)
    ok(api.post("/tokens", OPS, {"team_id": "t1", "token": "t1-c", "day": 1}), 200)
    for t in (T1, "t1-b", "t1-c"):     # held earlier, held now
        err(api.post("/tokens", OPS, {"team_id": "t2", "token": t, "day": 1}), 409, "token_taken")
        err(api.post("/tokens", OPS, {"team_id": "t1", "token": t, "day": 1}), 409, "token_taken")
    ok(api.get("/deployments/d1", "t1-c"))


def test_token_unknown_team(api):
    """§5 'An unknown team is 404 not_found.'"""
    err(api.post("/tokens", OPS, {"team_id": "t9", "token": "x-9", "day": 1}), 404, "not_found")


def test_token_both_or_neither(api):
    """§5 'The body names exactly one of role ... and team_id; anything else is 422 validation_failed.'"""
    err(api.post("/tokens", OPS, {"token": "x-1", "day": 1}), 422, "validation_failed")
    err(api.post("/tokens", OPS, {"team_id": "t1", "role": "feed", "token": "x-1", "day": 1}),
        422, "validation_failed")
    err(api.post("/tokens", OPS, {"role": "team", "token": "x-1", "day": 1}), 422, "validation_failed")
    err(api.post("/tokens", OPS, {"role": "ops", "token": "x-1", "day": 1}), 422, "validation_failed")
    err(api.post("/tokens", OPS, {"feed": False, "token": "x-1", "day": 1}), 422, "validation_failed")
    err(api.post("/tokens", OPS, {"feed": True, "scanner": True, "token": "x-1", "day": 1}), 422, "validation_failed")
    err(api.post("/tokens", OPS, {"feed": True, "team_id": "t1", "token": "x-1", "day": 1}), 422, "validation_failed")


@pytest.mark.parametrize("form", ["role", "flag"])
@pytest.mark.parametrize("role,old", [("feed", FEED), ("scanner", SCAN)])
def test_new_role_token(api, role, old, form):
    """§5 'Ops gives the feed, the scanner or a team a new token.' Body/answer forms per ruling R1."""
    desig = {"role": role} if form == "role" else {role: True}
    body = dict(desig, token="n-" + role, day=2)
    j = ok(api.post("/tokens", OPS, body), 200)
    assert j == {"token": dict(desig, day=2)}
    assert "n-" + role not in str(j)
    if role == "feed":
        err(api.release("libz", "1.0.0", 2), 401, "unauthenticated")
        ok(api.post("/releases", "n-feed", {"package": "libz", "version": "1.0.0", "day": 2}), 201)
    else:
        ok(api.release("libz", "1.0.0", 2))
        err(api.scan("d1", {"libz": "1.0.0"}, 2), 401, "unauthenticated")
        ok(api.post("/deployments/d1/scans", "n-scanner",
                    {"day": 2, "packages": [{"package": "libz", "version": "1.0.0"}]}), 200)
    err(api.post("/tokens", OPS, {"team_id": "t1", "token": old, "day": 2}), 409, "token_taken")


def test_error_shape(api):
    """§4 'Errors are {"error": {"code": "<code>", "message": "<text>"}}'"""
    r = api.get("/summary", None)
    j = r.json()
    assert set(j) == {"error"} and set(j["error"]) >= {"code", "message"}
