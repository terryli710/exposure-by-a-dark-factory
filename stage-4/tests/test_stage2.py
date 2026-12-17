"""Stage-2 behaviour over HTTP: ecosystems, versions, shared slots, yanks, freezes,
stage-1 import. Same service and fixtures as test_api.py (EXPOSURE_URL)."""
import json
import os

from test_api import RESET, c, code, get, post  # noqa: F401  (c is a fixture)

HERE = os.path.dirname(os.path.abspath(__file__))


def rel(c, pkg, ver, eco=None, day=0):
    body = {"package": pkg, "version": ver, "day": day}
    if eco:
        body["ecosystem"] = eco
    return post(c, "/releases", body, "tok-feed")


def scan(c, dep, pkgs, day=0):
    return post(c, f"/deployments/{dep}/scans", {"day": day, "packages": pkgs}, "tok-scan")


def test_ecosystem_is_part_of_the_package(c):
    r = rel(c, "libz", "2.0", "heron")
    assert r.status_code == 201
    assert r.json() == {"release": {"ecosystem": "heron", "package": "libz", "version": "2.0",
                                    "day": 0, "requires": []}}
    assert rel(c, "libz", "2.0.0", "crane").status_code == 201
    assert rel(c, "libz", "2.0.0").json()["release"]["ecosystem"] == "plain"
    for bad in (None, "", "Heron", " heron", 1):
        assert code(post(c, "/releases", {"ecosystem": bad, "package": "libz", "version": "2.0",
                                          "day": 0}, "tok-feed")) == "validation_failed"
    r = scan(c, "d1", [{"ecosystem": "heron", "package": "libz", "version": "2.0"},
                       {"package": "libz", "version": "2.0.0"},
                       {"ecosystem": "crane", "package": "libz", "version": "2.0.0"}])
    assert r.status_code == 200
    assert [(p["ecosystem"], p["package"]) for p in r.json()["deployment"]["packages"]] == [
        ("crane", "libz"), ("heron", "libz"), ("plain", "libz")]


def test_same_version_any_spelling_q1_q2(c):
    assert rel(c, "libz", "2.0", "heron").status_code == 201
    assert code(rel(c, "libz", "2.0.0", "heron")) == "already_released"
    r = scan(c, "d1", [{"ecosystem": "heron", "package": "libz", "version": "2.0.0"}], day=1)
    assert r.status_code == 200
    assert r.json()["deployment"]["packages"][0]["version"] == "2.0.0"   # as the scan wrote it
    adv = {"advisory_id": "H1", "ecosystem": "heron", "package": "libz", "severity": 50,
           "likelihood": 1, "day": 2, "ranges": [{"introduced": None, "fixed": "2.1"}]}
    assert post(c, "/advisories", adv, "tok-feed").status_code == 201
    e = get(c, "/exposures", "tok-ops").json()["exposures"]
    assert [(x["ecosystem"], x["version"], x["opened_day"]) for x in e] == [("heron", "2.0.0", 2)]
    # only the spelling changes: same exposure, new text
    scan(c, "d1", [{"ecosystem": "heron", "package": "libz", "version": "2"}], day=3)
    e = get(c, "/exposures", "tok-ops").json()["exposures"]
    assert [(x["version"], x["opened_day"]) for x in e] == [("2", 2)]
    bad = dict(adv, advisory_id="H2", ranges=[{"introduced": "2.0", "fixed": "2.0.0"}])
    assert code(post(c, "/advisories", bad, "tok-feed")) == "validation_failed"
    assert get(c, "/exposures", "tok-ops", ecosystem="heron").json()["exposures"]
    assert get(c, "/exposures", "tok-ops", ecosystem="crane").json()["exposures"] == []
    for q in ("ecosystem=", "ecosystem=Heron", "ecosystem=heron&ecosystem=heron"):
        r = c.get("/exposures?" + q, headers={"Authorization": "Bearer tok-ops"})
        assert code(r) == "validation_failed"


def test_yanks(c):
    rel(c, "libz", "1.0", "heron")
    rel(c, "libz", "2.0", "heron")
    y = {"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 1}
    r = post(c, "/yanks", y, "tok-feed")
    assert r.status_code == 200
    assert r.json() == {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0",
                                 "day": 1}}
    assert code(post(c, "/yanks", y, "tok-feed", key="y2")) == "already_yanked"
    assert code(post(c, "/yanks", dict(y, version="3.0"), "tok-feed")) == "unknown_release"
    assert code(post(c, "/yanks", dict(y, ecosystem="crane"), "tok-feed")) == "unknown_release"
    assert code(post(c, "/yanks", y, "tok-ops")) == "forbidden"
    # a scan may still report it; no plan upgrades to it
    scan(c, "d1", [{"ecosystem": "heron", "package": "libz", "version": "1.0"}], day=1)
    post(c, "/advisories", {"advisory_id": "H1", "ecosystem": "heron", "package": "libz",
                            "severity": 95, "likelihood": 1, "day": 1,
                            "ranges": [{"introduced": None, "fixed": "2.0"}]}, "tok-feed")
    assert scan(c, "d2", [{"ecosystem": "heron", "package": "libz", "version": "2.0"}],
                day=1).status_code == 200
    r = post(c, "/plans", {"day": 7, "slots": 3}, "tok-ops")
    assert r.json()["plan"]["upgrades"] == []


def test_freezes(c):
    f = {"deployment_id": "d1", "from": 7, "until": 7, "day": 1}
    r = post(c, "/freezes", f, "tok-t1")
    assert r.status_code == 201
    assert r.json() == {"freeze": f}
    assert code(post(c, "/freezes", dict(f, deployment_id="d2"), "tok-t1")) == "not_found"
    assert code(post(c, "/freezes", dict(f, deployment_id="dx"), "tok-ops")) == "not_found"
    assert code(post(c, "/freezes", dict(f, **{"from": 0}), "tok-ops")) == "validation_failed"
    assert code(post(c, "/freezes", dict(f, until=6), "tok-ops")) == "validation_failed"
    assert code(post(c, "/freezes", f, "tok-feed")) == "forbidden"
    rel(c, "libz", "1.0.0", day=1)
    rel(c, "libz", "2.0.0", day=1)
    for d in ("d1", "d2"):
        scan(c, d, [{"package": "libz", "version": "1.0.0"}], day=1)
    post(c, "/advisories", {"advisory_id": "A1", "package": "libz", "severity": 95,
                            "likelihood": 1, "day": 1,
                            "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "tok-feed")
    ups = post(c, "/plans", {"day": 7, "slots": 5}, "tok-ops").json()["plan"]["upgrades"]
    assert [u["deployment_id"] for u in ups] == ["d2"]          # d1 is frozen on day 7
    ups = post(c, "/plans", {"day": 14, "slots": 5}, "tok-ops").json()["plan"]["upgrades"]
    assert sorted(u["deployment_id"] for u in ups) == ["d1", "d2"]


def test_shared_slots_and_rule_4_q4(c):
    for v in ("1.0", "2.0", "2.1"):
        rel(c, "libz", v, "heron")
    rel(c, "libq", "1.0.0")
    rel(c, "libq", "2.0.0")
    for d in ("d1", "d2"):
        scan(c, d, [{"ecosystem": "heron", "package": "libz", "version": "1.0"},
                    {"package": "libq", "version": "1.0.0"}], day=1)
    post(c, "/advisories", {"advisory_id": "H1", "ecosystem": "heron", "package": "libz",
                            "severity": 95, "likelihood": 1, "day": 1,
                            "ranges": [{"introduced": None, "fixed": "2.0"}]}, "tok-feed")
    post(c, "/advisories", {"advisory_id": "Q1", "package": "libq", "severity": 20,
                            "likelihood": 1, "day": 1,
                            "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "tok-feed")
    # day 7: d1 (windows 0,3) and d2 (window 0) are in window
    ups = post(c, "/plans", {"day": 7, "slots": 1}, "tok-ops").json()["plan"]["upgrades"]
    # one slot: both heron upgrades share it (same package and version)
    assert {(u["deployment_id"], u["ecosystem"], u["package"]) for u in ups} == {
        ("d1", "heron", "libz"), ("d2", "heron", "libz")}
    assert len({u["version"] for u in ups}) == 1
    ups = post(c, "/plans", {"day": 14, "slots": 3}, "tok-ops").json()["plan"]["upgrades"]
    # 1 heron slot + 2 plain slots = 3: every candidate is on it
    assert len(ups) == 4


def test_stage1_import_replays_old_responses_q7(c):
    """The fixture was exported by the accepted stage-1 service (c7e3534); the
    responses beside it are what that service answered."""
    with open(os.path.join(HERE, "fixtures", "stage1-export.json")) as f:
        doc = json.load(f)
    with open(os.path.join(HERE, "fixtures", "stage1-responses.json")) as f:
        answers = json.load(f)
    assert c.post("/_test/import", json=doc).status_code == 204
    for a in answers:
        r = post(c, a["path"], a["body"], a["token"], key=a["key"])
        assert (r.status_code, r.json()) == (a["status"], a["response"]), a["key"]
    # everything read after the import carries the ecosystem
    dep = get(c, "/deployments/d1", "tok-ops").json()["deployment"]
    assert all(p["ecosystem"] == "plain" for p in dep["packages"])
    exp = get(c, "/exposures", "tok-ops").json()["exposures"]
    assert exp and all(e["ecosystem"] == "plain" for e in exp)
    # and the quarter continues: a stage-2 export round-trips
    out = c.get("/_test/export").text
    assert c.post("/_test/import", content=out).status_code == 204
    a = answers[0]
    r = post(c, a["path"], a["body"], a["token"], key=a["key"])
    assert (r.status_code, r.json()) == (a["status"], a["response"])
    bad = dict(doc, lines=doc["lines"][:-1])
    assert code(c.post("/_test/import", json=bad)) == "validation_failed"


def test_freeze_shortens_the_horizon_gap(c):
    """Improvement attempt 1 (T4): d1 is frozen on days 1-3, so after day 0 its next
    usable window is day 4. Its upgrade on day 0 removes 4 days of weight before it
    could next be upgraded; d2's (higher severity, but upgradable on day 1) removes 1.
    With one slot, the plan for day 0 must take d1."""
    for d in ("d1", "d2"):
        assert post(c, f"/deployments/{d}/changes",
                    {"day": 0, "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
                    "tok-ops").status_code == 200
    for p in ("libp", "libq"):
        rel(c, p, "1.0.0")
        rel(c, p, "1.1.0")
    scan(c, "d1", [{"package": "libp", "version": "1.0.0"}])
    scan(c, "d2", [{"package": "libq", "version": "1.0.0"}])
    for adv_id, p, sev in (("A-1", "libp", 50), ("A-2", "libq", 60)):
        post(c, "/advisories", {"advisory_id": adv_id, "package": p, "severity": sev,
                                "likelihood": 1, "day": 0,
                                "ranges": [{"introduced": None, "fixed": "1.1.0"}]}, "tok-feed")
    assert post(c, "/freezes", {"deployment_id": "d1", "from": 1, "until": 3, "day": 0},
                "tok-ops").status_code == 201
    ups = post(c, "/plans", {"day": 0, "slots": 1}, "tok-ops").json()["plan"]["upgrades"]
    assert [(u["deployment_id"], u["package"]) for u in ups] == [("d1", "libp")]


def test_exposure_fields_derived_on_read_survive_import(c):
    """Import-time change: an open exposure is kept as its opened day only; fix_by
    comes from that day and the severity, the version from the latest scan. Both must
    read the same after an in-range version change (R12) and after export/import."""
    for v in ("1.0.0", "1.0.1", "2.0.0"):
        rel(c, "libz", v)
    scan(c, "d1", [{"package": "libz", "version": "1.0.0"}], day=1)
    post(c, "/advisories", {"advisory_id": "A1", "package": "libz", "severity": 75,
                            "likelihood": 1, "day": 2,
                            "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "tok-feed")
    scan(c, "d1", [{"package": "libz", "version": "1.0.1"}], day=5)   # still held
    e = get(c, "/exposures", "tok-ops").json()["exposures"]
    assert [(x["version"], x["opened_day"], x["fix_by"]) for x in e] == [("1.0.1", 2, 32)]
    out = c.get("/_test/export").text
    assert c.post("/_test/import", content=out).status_code == 204
    assert get(c, "/exposures", "tok-ops").json()["exposures"] == e
    scan(c, "d1", [{"package": "libz", "version": "2.0.0"}], day=6)   # closes it
    assert get(c, "/exposures", "tok-ops").json()["exposures"] == []
