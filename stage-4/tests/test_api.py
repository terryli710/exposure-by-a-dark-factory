"""API tests against a running service: EXPOSURE_URL (default http://localhost:18200)."""
import itertools
import os
import socket

import httpx
import pytest

URL = os.environ.get("EXPOSURE_URL", "http://localhost:18200")
_keys = itertools.count()

RESET = {
    "teams": [{"team_id": "t1", "token": "tok-t1"}, {"team_id": "t2", "token": "tok-t2"}],
    "deployments": [
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
        {"deployment_id": "d2", "team_id": "t2", "criticality": 5, "windows": [0]},
        {"deployment_id": "d3", "team_id": "t1", "criticality": 1, "windows": [1]},
    ],
    "feed_token": "tok-feed", "scanner_token": "tok-scan", "ops_token": "tok-ops",
}


@pytest.fixture
def c():
    with httpx.Client(base_url=URL, timeout=10) as client:
        r = client.post("/_test/reset", json=RESET)
        assert r.status_code == 204
        yield client


def post(c, path, body, tok, key=None):
    key = key or f"k{next(_keys)}"
    return c.post(path, json=body, headers={"Authorization": f"Bearer {tok}",
                                             "Idempotency-Key": key})


def get(c, path, tok, **params):
    return c.get(path, params=params, headers={"Authorization": f"Bearer {tok}"})


def raw_status(request_line, auth):
    u = httpx.URL(URL)
    with socket.create_connection((u.host, u.port or 80), timeout=10) as sock:
        sock.sendall(f"{request_line} HTTP/1.1\r\nHost: x\r\nAuthorization: {auth}\r\n"
                     f"Connection: close\r\n\r\n".encode("latin-1"))
        data = b""
        while chunk := sock.recv(65536):
            data += chunk
    return int(data.split(b" ", 2)[1])


def code(r):
    return r.json()["error"]["code"]


def test_auth_and_permissions(c):
    assert c.get("/summary").status_code == 401
    assert get(c, "/summary", "nope").status_code == 401
    assert get(c, "/summary", "tok-feed").status_code == 403
    assert get(c, "/deployments/d2", "tok-t1").status_code == 404
    assert get(c, "/deployments/d1", "tok-t1").status_code == 200
    assert get(c, "/deployments/zz", "tok-ops").status_code == 404
    r = post(c, "/releases", {"package": "libz", "version": "1.0.0", "day": 0}, "tok-scan")
    assert r.status_code == 403 and code(r) == "forbidden"


def test_bearer_exact_r16(c):
    """R16: exactly 'Bearer ' followed by the token; anything else is 401."""
    for auth in ["bearer tok-ops", "BEARER tok-ops", "Bearer  tok-ops", "Bearertok-ops",
                 "tok-ops", "Basic tok-ops"]:
        r = c.get("/summary", headers={"Authorization": auth})
        assert r.status_code == 401, auth
        assert code(r) == "unauthenticated"
    # httpx refuses to send these; write them on a raw socket
    for auth in ["Bearer tok-ops ", "Bearer\ttok-ops", "Bearer "]:
        assert raw_status("GET /summary", auth) == 401, repr(auth)
    assert c.get("/summary", headers={"Authorization": "Bearer tok-ops"}).status_code == 200


def test_summary_follows_writes(c):
    """The summary answer is cached between writes; every write must refresh it."""
    assert get(c, "/summary", "tok-ops").json()["open_exposures"] == 0
    setup_libz(c)
    adv = {"advisory_id": "A1", "package": "libz", "severity": 75, "likelihood": 10, "day": 1,
           "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}]}
    assert post(c, "/advisories", adv, "tok-feed").status_code == 201
    scan = {"day": 1, "packages": [{"package": "libz", "version": "1.0.0"}]}
    assert post(c, "/deployments/d1/scans", scan, "tok-scan").status_code == 200
    s1 = get(c, "/summary", "tok-ops").json()
    assert s1["open_exposures"] == 1 and s1["exploited_open"] == 0
    assert post(c, "/advisories/A1/exploited", {"day": 2}, "tok-feed").status_code == 200
    s2 = get(c, "/summary", "tok-ops").json()
    assert s2["exploited_open"] == 1 and s2["risk"] == 10 * s1["risk"] and s2["day"] == 2


def test_validation(c):
    bad = [
        {"package": "libz", "version": "01.0.0", "day": 0},
        {"package": "libz", "version": "1.0", "day": 0},
        {"package": "Libz", "version": "1.0.0", "day": 0},
        {"package": "libz", "version": "1.0.0", "day": -1},
        {"package": "libz", "version": "1.0.0", "day": True},
        {"package": "libz", "version": "1.0.0", "day": 1.0},
        {"package": "libz", "version": "1.0.0", "day": 0, "x": 1},
        {"package": "libz", "version": "1234567890.0.0", "day": 0},
        {"package": "libz", "day": 0},
    ]
    for b in bad:
        r = post(c, "/releases", b, "tok-feed")
        assert r.status_code == 422, b
    r = c.post("/releases", content=b"{", headers={"Authorization": "Bearer tok-feed",
                                                   "Idempotency-Key": "x"})
    assert r.status_code == 422
    r = c.post("/releases", json={"package": "libz", "version": "1.0.0", "day": 0},
               headers={"Authorization": "Bearer tok-feed"})
    assert r.status_code == 422
    adv = {"advisory_id": "A1", "package": "libz", "severity": 75, "likelihood": 1, "day": 0}
    for ranges in ([], [{"introduced": "1.2.0", "fixed": "1.0.0"}], [{"introduced": None}],
                   [{"introduced": None, "fixed": None, "x": None}]):
        assert post(c, "/advisories", dict(adv, ranges=ranges), "tok-feed").status_code == 422


def test_releases_and_stale(c):
    r = post(c, "/releases", {"package": "libz", "version": "1.2.0", "day": 5}, "tok-feed")
    assert r.status_code == 201
    assert r.json() == {"release": {"ecosystem": "plain", "package": "libz",
                                    "version": "1.2.0", "day": 5, "requires": []}}
    r = post(c, "/releases", {"package": "libz", "version": "1.2.0", "day": 5}, "tok-feed")
    assert r.status_code == 409 and code(r) == "already_released"
    r = post(c, "/releases", {"package": "libz", "version": "1.3.0", "day": 4}, "tok-feed")
    assert r.status_code == 409 and code(r) == "stale_time"
    assert get(c, "/summary", "tok-ops").json()["day"] == 5


def setup_libz(c):
    for v in ("1.0.0", "1.1.0", "1.2.0", "2.0.0"):
        assert post(c, "/releases", {"package": "libz", "version": v, "day": 0},
                    "tok-feed").status_code == 201


def test_exposure_lifecycle(c):
    setup_libz(c)
    r = post(c, "/deployments/d1/scans", {"day": 4, "packages": [
        {"package": "libz", "version": "1.0.0"}]}, "tok-scan")
    assert r.status_code == 200
    assert r.json()["deployment"]["last_scan_day"] == 4
    r = post(c, "/advisories", {"advisory_id": "A1", "package": "libz",
                                "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                                "severity": 75, "likelihood": 120, "day": 5}, "tok-feed")
    assert r.status_code == 201
    assert r.json()["advisory"]["exploited_day"] is None
    ex = get(c, "/exposures", "tok-ops").json()
    assert ex["exposures"] == [{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "plain", "package": "libz",
                                "version": "1.0.0", "via": ["libz"], "opened_day": 5, "fix_by": 35,
                                "exploited": False, "overdue": False, "accepted_until": None}]
    # version change inside range keeps exposure
    post(c, "/deployments/d1/scans", {"day": 6, "packages": [
        {"package": "libz", "version": "1.1.0"}]}, "tok-scan")
    e = get(c, "/exposures", "tok-ops").json()["exposures"][0]
    assert e["opened_day"] == 5 and e["version"] == "1.1.0"
    assert get(c, "/exposures", "tok-t2").json()["exposures"] == []
    assert get(c, "/exposures", "tok-t2", deployment_id="d1").status_code == 404
    r = post(c, "/advisories/A1/exploited", {"day": 7}, "tok-feed")
    assert r.status_code == 200 and r.json()["advisory"]["exploited_day"] == 7
    assert code(post(c, "/advisories/A1/exploited", {"day": 7}, "tok-feed")) == "already_exploited"
    s = get(c, "/summary", "tok-ops").json()
    assert s == {"day": 7, "open_exposures": 1, "overdue": 0, "exploited_open": 1,
                 "risk": 3 * 75 * 10}
    # overdue
    post(c, "/releases", {"package": "other", "version": "0.0.1", "day": 36}, "tok-feed")
    s = get(c, "/summary", "tok-ops").json()
    assert s["overdue"] == 1 and s["risk"] == 3 * 75 * 50
    # close then reopen is a new exposure
    post(c, "/deployments/d1/scans", {"day": 40, "packages": [
        {"package": "libz", "version": "1.2.0"}]}, "tok-scan")
    assert get(c, "/exposures", "tok-ops").json()["exposures"] == []
    post(c, "/deployments/d1/scans", {"day": 40, "packages": [
        {"package": "libz", "version": "1.0.0"}]}, "tok-scan")
    e = get(c, "/exposures", "tok-ops").json()["exposures"][0]
    assert e["opened_day"] == 40 and e["fix_by"] == 70


def test_scan_errors(c):
    setup_libz(c)
    r = post(c, "/deployments/d1/scans", {"day": 1, "packages": [
        {"package": "libz", "version": "1.0.0"}, {"package": "libz", "version": "1.1.0"}]},
        "tok-scan")
    assert r.status_code == 422
    r = post(c, "/deployments/d1/scans", {"day": 1, "packages": [
        {"package": "libz", "version": "9.0.0"}]}, "tok-scan")
    assert r.status_code == 409 and code(r) == "unknown_release"


def test_idempotency(c):
    body = {"package": "libz", "version": "1.0.0", "day": 3}
    r1 = post(c, "/releases", body, "tok-feed", key="same")
    r2 = post(c, "/releases", body, "tok-feed", key="same")
    assert r1.status_code == r2.status_code == 201 and r1.json() == r2.json()
    r3 = post(c, "/releases", dict(body, version="1.0.1"), "tok-feed", key="same")
    assert r3.status_code == 409 and code(r3) == "idempotency_key_reuse"
    # refusal remembered
    r = post(c, "/releases", {"package": "libz", "version": "1.0.0", "day": 3}, "tok-feed", key="b")
    assert code(r) == "already_released"
    post(c, "/releases", {"package": "x", "version": "1.0.0", "day": 9}, "tok-feed")
    r = post(c, "/releases", body, "tok-feed", key="same")
    assert r.status_code == 201  # repeat recognised before stale_time
    # keys are per caller and survive a new token
    r = post(c, "/tokens", {"feed": True, "token": "tok-feed2", "day": 9}, "tok-ops")
    assert r.status_code == 200 and r.json() == {"token": {"feed": True, "day": 9}}
    assert get(c, "/summary", "tok-ops").status_code == 200
    assert post(c, "/releases", body, "tok-feed2", key="same").status_code == 201
    assert post(c, "/releases", body, "tok-feed", key="same").status_code == 401


def test_tokens(c):
    r = post(c, "/tokens", {"team_id": "t1", "token": "new-t1", "day": 12}, "tok-ops")
    assert r.status_code == 200 and r.json() == {"token": {"team_id": "t1", "day": 12}}
    assert get(c, "/deployments/d1", "tok-t1").status_code == 401
    assert get(c, "/deployments/d1", "new-t1").status_code == 200
    r = post(c, "/tokens", {"team_id": "t2", "token": "tok-t1", "day": 12}, "tok-ops")
    assert code(r) == "token_taken"
    r = post(c, "/tokens", {"team_id": "zz", "token": "q", "day": 12}, "tok-ops")
    assert r.status_code == 404
    for b in ({"token": "q", "day": 12}, {"team_id": "t1", "feed": True, "token": "q", "day": 12},
              {"role": "ops", "token": "q", "day": 12}):
        assert post(c, "/tokens", b, "tok-ops").status_code == 422
    r = post(c, "/tokens", {"role": "scanner", "token": "s2", "day": 12}, "tok-ops")
    assert r.status_code == 200 and r.json() == {"token": {"role": "scanner", "day": 12}}


def test_plan_rules(c):
    setup_libz(c)
    post(c, "/deployments/d1/scans", {"day": 0, "packages": [
        {"package": "libz", "version": "1.0.0"}]}, "tok-scan")
    post(c, "/deployments/d2/scans", {"day": 0, "packages": [
        {"package": "libz", "version": "1.0.0"}]}, "tok-scan")
    post(c, "/advisories", {"advisory_id": "A1", "package": "libz",
                            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                            "severity": 95, "likelihood": 1, "day": 0}, "tok-feed")
    post(c, "/advisories", {"advisory_id": "A2", "package": "libz",
                            "ranges": [{"introduced": "1.2.0", "fixed": "2.0.0"}],
                            "severity": 50, "likelihood": 1, "day": 0}, "tok-feed")
    r = post(c, "/plans", {"day": 7, "slots": 1}, "tok-ops")
    assert r.status_code == 201
    # d2 has crit 5; both have windows on day 0 (7 mod 7)
    assert r.json()["plan"]["upgrades"] == [{"deployment_id": "d2", "ecosystem": "plain",
                                             "package": "libz", "version": "2.0.0"}]
    assert code(post(c, "/plans", {"day": 7, "slots": 1}, "tok-ops")) == "already_planned"
    r = post(c, "/plans", {"day": 8, "slots": 5}, "tok-ops")
    assert r.json()["plan"]["upgrades"] == []  # day 8 = weekday 1: d3 runs nothing
    r = post(c, "/plans", {"day": 14, "slots": 5}, "tok-ops")
    assert len(r.json()["plan"]["upgrades"]) == 2


def test_changes(c):
    r = post(c, "/deployments/d1/changes", {"day": 2, "windows": [6, 1]}, "tok-ops")
    assert r.status_code == 200 and r.json()["deployment"]["windows"] == [6, 1]
    assert post(c, "/deployments/d1/changes", {"day": 2}, "tok-ops").status_code == 422
    assert post(c, "/deployments/d1/changes", {"day": 2, "criticality": 6},
                "tok-ops").status_code == 422


def test_pagination(c):
    setup_libz(c)
    for d in ("d1", "d2", "d3"):
        post(c, f"/deployments/{d}/scans", {"day": 0, "packages": [
            {"package": "libz", "version": "1.0.0"}]}, "tok-scan")
    for a in ("A1", "A2"):
        post(c, "/advisories", {"advisory_id": a, "package": "libz",
                                "ranges": [{"introduced": None, "fixed": "1.2.0"}],
                                "severity": 10, "likelihood": 1, "day": 0}, "tok-feed")
    r = get(c, "/exposures", "tok-ops", limit=4).json()
    assert len(r["exposures"]) == 4 and r["has_more"]
    r = get(c, "/exposures", "tok-ops", limit=4, after="d2/A2").json()
    assert [(e["deployment_id"], e["advisory_id"]) for e in r["exposures"]] == [
        ("d3", "A1"), ("d3", "A2")] and not r["has_more"]
    assert get(c, "/exposures", "tok-ops", limit=0).status_code == 422
    assert get(c, "/exposures", "tok-ops", after="d1").status_code == 422
    assert len(get(c, "/exposures", "tok-t1").json()["exposures"]) == 4


def test_export_import(c):
    setup_libz(c)
    post(c, "/releases", {"package": "x", "version": "1.0.0", "day": 3}, "tok-feed", key="kk")
    doc = c.get("/_test/export").json()
    assert c.post("/_test/import", json={"teams": [], "deployments": []}).status_code == 422
    assert c.post("/_test/import", json=RESET).status_code == 422
    assert c.post("/_test/reset", json=RESET).status_code == 204
    assert c.post("/_test/import", json=doc).status_code == 204
    assert get(c, "/summary", "tok-ops").json()["day"] == 3
    r = post(c, "/releases", {"package": "x", "version": "1.0.0", "day": 3}, "tok-feed", key="kk")
    assert r.status_code == 201


def test_spare_slots_go_to_preventive_upgrades(c):
    """Closing upgrades come first; spare slots move packages in window to the newest
    release no advisory holds; nothing for deployments out of window."""
    setup_libz(c)
    for v in ("1.0.0", "1.1.0"):
        assert post(c, "/releases", {"package": "libq", "version": v, "day": 0},
                    "tok-feed").status_code == 201
    adv = {"advisory_id": "A1", "package": "libz", "severity": 75, "likelihood": 10, "day": 0,
           "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}]}
    assert post(c, "/advisories", adv, "tok-feed").status_code == 201
    both = {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"},
                                   {"package": "libq", "version": "1.0.0"}]}
    for d in ("d1", "d3"):
        assert post(c, f"/deployments/{d}/scans", both, "tok-scan").status_code == 200
    one = post(c, "/plans", {"day": 0, "slots": 1}, "tok-ops").json()["plan"]["upgrades"]
    assert one == [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz",
                    "version": "2.0.0"}]
    c.post("/_test/reset", json=RESET)
    setup_libz(c)
    for v in ("1.0.0", "1.1.0"):
        post(c, "/releases", {"package": "libq", "version": v, "day": 0}, "tok-feed")
    post(c, "/advisories", adv, "tok-feed")
    for d in ("d1", "d3"):
        post(c, f"/deployments/{d}/scans", both, "tok-scan")
    ups = post(c, "/plans", {"day": 0, "slots": 5}, "tok-ops").json()["plan"]["upgrades"]
    assert {(u["deployment_id"], u["package"], u["version"]) for u in ups} == {
        ("d1", "libz", "2.0.0"), ("d1", "libq", "1.1.0")}
