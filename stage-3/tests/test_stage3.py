"""Stage-3 behaviour over HTTP: requirements, via, rules 3 and 4 with requirements,
reading the past (as_of), stage-2 import. Same service as test_api.py (EXPOSURE_URL)."""
import json
import os

from test_api import RESET, c, code, get, post  # noqa: F401  (c is a fixture)

HERE = os.path.dirname(os.path.abspath(__file__))


def rel(c, pkg, ver, requires=None, eco=None, day=0):
    body = {"package": pkg, "version": ver, "day": day}
    if eco:
        body["ecosystem"] = eco
    if requires is not None:
        body["requires"] = requires
    return post(c, "/releases", body, "tok-feed")


def req(pkg, intro=None, fixed=None):
    return {"package": pkg, "range": {"introduced": intro, "fixed": fixed}}


def scan(c, dep, pkgs, day=0):
    body = {"day": day, "packages": [{"package": p, "version": v} for p, v in pkgs]}
    return post(c, f"/deployments/{dep}/scans", body, "tok-scan")


def adv(c, adv_id, pkg, fixed, day=0, severity=50, intro=None):
    return post(c, "/advisories", {"advisory_id": adv_id, "package": pkg, "severity": severity,
                                   "likelihood": 1, "day": day,
                                   "ranges": [{"introduced": intro, "fixed": fixed}]},
                "tok-feed")


def every_day(c, day=0):
    for d in ("d1", "d2", "d3"):
        assert post(c, f"/deployments/{d}/changes",
                    {"day": day, "windows": [0, 1, 2, 3, 4, 5, 6]}, "tok-ops").status_code == 200


def plan(c, day, slots):
    r = post(c, "/plans", {"day": day, "slots": slots}, "tok-ops")
    assert r.status_code == 201, r.text
    return sorted((u["deployment_id"], u["package"], u["version"])
                  for u in r.json()["plan"]["upgrades"])


# ---- requirements on releases (P8) --------------------------------------------------
def test_release_record_shows_requires(c):
    r = rel(c, "api", "1.0.0")
    assert r.status_code == 201
    assert r.json()["release"]["requires"] == []
    body = [req("libz", "1.0.0", "2.0.0"), req("auth", None, None), req("cfg", "1.2.0", None)]
    r = rel(c, "api", "1.1.0", body)
    assert r.status_code == 201
    # in request order, bounds as written (a required package need not be released)
    assert r.json()["release"]["requires"] == body
    r = rel(c, "web", "2.0", [req("tpl", "1.0", "1.10")], eco="heron")
    assert r.status_code == 201
    assert r.json()["release"]["requires"] == [req("tpl", "1.0", "1.10")]


def test_requires_validation_p8(c):
    bad = [
        [req(f"p{i}") for i in range(11)],                       # more than 10
        [req("api")],                                            # itself
        [req("libz"), req("libz", "1.0.0")],                     # same package twice
        None, {}, "libz", 3,                                     # not a list
        [None], ["libz"], [{"package": "libz"}],                 # bad entries
        [{"range": {"introduced": None, "fixed": None}}],
        [{"package": "libz", "range": {"introduced": None}}],
        [{"package": "libz", "range": [None, None]}],
        [{"package": "", "range": {"introduced": None, "fixed": None}}],
        [{"package": 7, "range": {"introduced": None, "fixed": None}}],
        [req("libz", "1.x", None)],                              # bound outside the grammar
        [req("libz", "2.0.0", "1.0.0")],                         # bounds not increasing
        [req("libz", "1.0.0", "1.0.0")],
        [dict(req("libz"), ecosystem="plain")],                  # unknown key in an entry
        [dict(req("libz"), note="x")],
        [{"package": "libz", "range": {"introduced": None, "fixed": None, "x": 1}}],
    ]
    for i, value in enumerate(bad):
        r = post(c, "/releases", {"package": "api", "version": "1.0.0", "day": 0,
                                  "requires": value}, "tok-feed")
        assert (r.status_code, code(r)) == (422, "validation_failed"), (i, value)
    assert rel(c, "api", "1.0.0", [req(f"p{i}") for i in range(10)]).status_code == 201


# ---- via (P1, P9, P11) --------------------------------------------------------------
def test_via_follows_requirements_with_cycles(c):
    rel(c, "app", "1.0.0", [req("orm", "1.0.0", None), req("ghost")])   # ghost is not run
    rel(c, "orm", "1.0.0", [req("libz", None, "1.5.0")])              # broken: still an edge
    rel(c, "libz", "2.0.0")
    rel(c, "libz", "3.0.0")
    rel(c, "cli", "1.0.0", [req("libz")])
    rel(c, "ca", "1.0.0", [req("cb")])                                # ca <-> cb: a cycle
    rel(c, "cb", "1.0.0", [req("ca")])
    rel(c, "solo", "1.0.0")
    scan(c, "d1", [("app", "1.0.0"), ("orm", "1.0.0"), ("libz", "2.0.0"), ("cli", "1.0.0"),
                   ("ca", "1.0.0"), ("cb", "1.0.0"), ("solo", "1.0.0")], day=1)
    for a, p in (("A-app", "app"), ("A-orm", "orm"), ("A-libz", "libz"),
                 ("A-ca", "ca"), ("A-solo", "solo")):
        adv(c, a, p, "9.0.0", day=2)
    ex = get(c, "/exposures", "tok-ops", deployment_id="d1").json()["exposures"]
    via = {e["package"]: e["via"] for e in ex}
    assert via == {"app": ["app"], "orm": ["app"], "libz": ["app", "cli"], "ca": [],
                   "solo": ["solo"]}
    # a scan that changes only via keeps the exposure (P11)
    scan(c, "d1", [("orm", "1.0.0"), ("libz", "2.0.0"), ("cli", "1.0.0"),
                   ("ca", "1.0.0"), ("cb", "1.0.0"), ("solo", "1.0.0")], day=3)
    ex = get(c, "/exposures", "tok-ops", deployment_id="d1").json()["exposures"]
    got = {e["package"]: (e["via"], e["opened_day"]) for e in ex}
    assert got["libz"] == (["cli", "orm"], 2) and got["orm"] == (["orm"], 2)


# ---- rule 3 third sentence (P2) and rule 4 (P3) -------------------------------------
def _api_world(c):
    """d1 runs api 1.0.0 and libz 1.0.0; api 1.0.0 needs libz below 2.0.0. Only
    libz 2.0.0 closes A1, and only api 2.0.0 accepts it."""
    every_day(c)
    rel(c, "libz", "1.0.0")
    rel(c, "libz", "2.0.0")
    rel(c, "api", "1.0.0", [req("libz", "1.0.0", "2.0.0")])
    rel(c, "api", "1.5.0", [req("libz", "1.0.0", "2.0.0")])
    rel(c, "api", "2.0.0", [req("libz", "2.0.0", None)])
    scan(c, "d1", [("api", "1.0.0"), ("libz", "1.0.0")])
    adv(c, "A1", "libz", "2.0.0", severity=90)


def test_rule3_requirement_on_the_upgraded_package(c):
    _api_world(c)
    # one plain slot: libz alone breaks api's requirement, so nothing is allowed
    assert plan(c, 1, 1) == []
    # two slots: libz with the api version that accepts it
    assert plan(c, 2, 2) == [("d1", "api", "2.0.0"), ("d1", "libz", "2.0.0")]


def test_rule3_requirement_of_the_upgraded_package(c):
    every_day(c)
    rel(c, "libz", "1.0.0")
    rel(c, "libz", "1.1.0", [req("zcore", "2.0.0", None)])   # needs zcore 2
    rel(c, "libz", "1.2.0", [req("zlib2")])                   # needs a package not run
    rel(c, "zcore", "1.0.0")
    rel(c, "zcore", "2.0.0")
    scan(c, "d1", [("libz", "1.0.0"), ("zcore", "1.0.0")])
    adv(c, "A1", "libz", "1.1.0", severity=90)
    # 1.2.0 can never be allowed (P2); 1.1.0 forces zcore 2.0.0 (two slots). With one
    # slot, zcore 2.0.0 alone is the allowed spare-slot upgrade.
    assert plan(c, 1, 1) == [("d1", "zcore", "2.0.0")]
    assert plan(c, 2, 5) == [("d1", "libz", "1.1.0"), ("d1", "zcore", "2.0.0")]


def test_rule3_dead_end_and_rule4_with_other_deployments(c):
    every_day(c)
    rel(c, "libz", "1.0.0")
    rel(c, "libz", "2.0.0")
    rel(c, "worker", "1.0.0", [req("libz", None, "2.0.0")])   # no newer worker at all
    rel(c, "libq", "1.0.0")
    rel(c, "libq", "1.1.0")
    scan(c, "d1", [("worker", "1.0.0"), ("libz", "1.0.0")])
    scan(c, "d2", [("libq", "1.0.0")])
    adv(c, "A1", "libz", "2.0.0", severity=90)
    adv(c, "A2", "libq", "1.1.0", severity=10)
    # d1 cannot close A1 at any slot count; d2 must still get its upgrade (rule 4)
    assert plan(c, 1, 3) == [("d2", "libq", "1.1.0")]


def test_rule4_completion_finds_multi_upgrade_sets(c):
    """The plan takes fewer than `slots` only when no allowed set closes an open
    exposure: here every libz closing version needs api to move too."""
    _api_world(c)
    rel(c, "libq", "1.0.0")
    rel(c, "libq", "1.1.0")
    scan(c, "d2", [("libq", "1.0.0")])
    adv(c, "A2", "libq", "1.1.0", severity=99)
    got = plan(c, 1, 3)
    assert got == [("d1", "api", "2.0.0"), ("d1", "libz", "2.0.0"), ("d2", "libq", "1.1.0")]
    assert plan(c, 2, 2) in ([("d2", "libq", "1.1.0")],
                             [("d1", "api", "2.0.0"), ("d1", "libz", "2.0.0")])


def test_preventive_upgrades_respect_requirements(c):
    every_day(c)
    rel(c, "libz", "1.0.0")
    rel(c, "libz", "1.1.0")
    rel(c, "api", "1.0.0", [req("libz", None, "1.1.0")])
    scan(c, "d1", [("api", "1.0.0"), ("libz", "1.0.0")])
    # nothing is exposed; libz 1.1.0 would be a spare-slot upgrade but breaks api
    assert plan(c, 1, 5) == []


# ---- reading the past (P4, P5, P6, P11, P12) -----------------------------------------
def _history(c):
    rel(c, "libz", "1.0.0")
    rel(c, "libz", "2.0.0")
    rel(c, "libq", "1.0.0")
    scan(c, "d1", [("libz", "1.0.0"), ("libq", "1.0.0")], day=1)
    adv(c, "A1", "libz", "2.0.0", day=2, severity=80)            # fix_by 32
    assert post(c, "/advisories/A1/exploited", {"day": 4}, "tok-feed").status_code == 200
    assert post(c, "/deployments/d1/changes", {"day": 5, "criticality": 5, "windows": [2]},
                "tok-ops").status_code == 200
    scan(c, "d1", [("libz", "2.0.0"), ("libq", "1.0.0")], day=6)  # closes A1
    rel(c, "libq", "2.0.0", [req("libz", "2.0.0", None)], day=7)
    scan(c, "d1", [("libz", "2.0.0"), ("libq", "2.0.0")], day=7)
    assert post(c, "/tokens", {"team_id": "t2", "token": "tok-t2x", "day": 40},
                "tok-ops").status_code == 200


def test_as_of_exposures_and_flags(c):
    _history(c)
    def at(x, tok="tok-ops"):
        r = get(c, "/exposures", tok, as_of=str(x))
        assert r.status_code == 200, r.text
        return [(e["advisory_id"], e["version"], e["exploited"], e["overdue"], e["via"])
                for e in r.json()["exposures"]]
    assert at(1) == []
    assert at(2) == [("A1", "1.0.0", False, False, ["libz"])]
    assert at(4) == [("A1", "1.0.0", True, False, ["libz"])]
    assert at(5, "tok-t1") == [("A1", "1.0.0", True, False, ["libz"])]   # P5
    assert at(6) == []
    assert at(40) == []
    assert get(c, "/exposures", "tok-t2x", as_of="4").json()["exposures"] == []


def test_as_of_overdue_and_summary(c):
    rel(c, "libz", "1.0.0")
    rel(c, "libz", "2.0.0")
    scan(c, "d2", [("libz", "1.0.0")], day=1)
    adv(c, "A1", "libz", "2.0.0", day=2, severity=95)             # fix_by 9
    assert post(c, "/deployments/d2/changes", {"day": 20, "criticality": 2},
                "tok-ops").status_code == 200
    ex9 = get(c, "/exposures", "tok-ops", as_of="9").json()["exposures"]
    ex10 = get(c, "/exposures", "tok-ops", as_of="10").json()["exposures"]
    assert [e["overdue"] for e in ex9] == [False] and [e["overdue"] for e in ex10] == [True]
    s = get(c, "/summary", "tok-ops", as_of="10").json()
    now = get(c, "/summary", "tok-ops").json()
    assert s["day"] == 10 and now["day"] == 20
    assert s != now
    # the same summary as the current one when as_of is the highest day
    assert get(c, "/summary", "tok-ops", as_of="20").json() == now


def test_as_of_deployment(c):
    _history(c)
    d = get(c, "/deployments/d1", "tok-ops", as_of="0").json()["deployment"]
    assert (d["criticality"], d["windows"], d["packages"], d["last_scan_day"]) == (3, [0, 3], [], None)
    d = get(c, "/deployments/d1", "tok-ops", as_of="5").json()["deployment"]
    assert (d["criticality"], d["windows"], d["last_scan_day"]) == (5, [2], 1)
    assert [(p["package"], p["version"]) for p in d["packages"]] == [("libq", "1.0.0"),
                                                                     ("libz", "1.0.0")]
    d = get(c, "/deployments/d1", "tok-ops", as_of="7").json()["deployment"]
    assert d == get(c, "/deployments/d1", "tok-ops").json()["deployment"]


def test_as_of_validation_and_order(c):
    _history(c)
    for bad in ("-1", "01", "+1", "", "1.0", "41", "x", " 1", "1e1", "9" * 30):
        r = get(c, "/summary", "tok-ops", as_of=bad)
        assert (r.status_code, code(r)) == (422, "validation_failed"), bad
    assert get(c, "/summary", "tok-ops", as_of="40").status_code == 200
    assert c.get("/summary?as_of=1&as_of=1", headers={"Authorization": "Bearer tok-ops"}
                 ).status_code == 422
    # token, caller, path id first
    assert c.get("/summary", params={"as_of": "x"}).status_code == 401
    assert get(c, "/summary", "tok-feed", as_of="x").status_code == 403
    assert get(c, "/deployments/zz", "tok-ops", as_of="x").status_code == 404
    assert get(c, "/deployments/d2", "tok-t1", as_of="x").status_code == 404
    r = get(c, "/exposures", "tok-ops", as_of="x", limit="0")
    assert r.status_code == 422 and "limit" in r.json()["error"]["message"]
    r = get(c, "/exposures", "tok-ops", as_of="x", after="bad")
    assert r.status_code == 422 and "after" in r.json()["error"]["message"]


def test_as_of_survives_export_import(c):
    _history(c)
    reads = [get(c, p, "tok-ops", as_of=str(x)).json()
             for x in (0, 2, 4, 5, 6, 7, 40) for p in ("/exposures", "/summary", "/deployments/d1")]
    doc = c.get("/_test/export").text
    assert c.post("/_test/import", content=doc).status_code == 204
    again = [get(c, p, "tok-ops", as_of=str(x)).json()
             for x in (0, 2, 4, 5, 6, 7, 40) for p in ("/exposures", "/summary", "/deployments/d1")]
    assert again == reads
    # a document re-encoded with the same meaning imports too
    assert c.post("/_test/import", content=json.dumps(json.loads(doc), indent=2)
                  ).status_code == 204
    assert get(c, "/summary", "tok-ops", as_of="0").status_code == 200   # no floor of its own


def test_no_floor_after_reset(c):
    assert get(c, "/summary", "tok-ops", as_of="0").json()["day"] == 0


# ---- stage-2 import (P6, P7) ---------------------------------------------------------
def test_stage2_import_replays_old_responses(c):
    """The fixture was exported by the accepted stage-2 service (05f0c74); the
    responses beside it are what that service answered."""
    with open(os.path.join(HERE, "fixtures", "stage2-export.json")) as f:
        doc = json.load(f)
    with open(os.path.join(HERE, "fixtures", "stage2-responses.json")) as f:
        answers = json.load(f)
    assert c.post("/_test/import", json=doc).status_code == 204
    for a in answers["posts"]:
        r = post(c, a["path"], a["body"], a["token"], key=a["key"])
        assert (r.status_code, r.json()) == (a["status"], a["response"]), a["key"]
    # current reads are the stage-2 ones plus via
    ex = get(c, "/exposures", "tok-ops").json()
    for e in ex["exposures"]:
        assert e.pop("via") == [e["package"]]
    assert ex == answers["reads"]["/exposures"]
    assert get(c, "/summary", "tok-ops").json() == answers["reads"]["/summary"]
    for d in ("d1", "d2"):
        assert get(c, f"/deployments/{d}", "tok-ops").json() == answers["reads"][f"/deployments/{d}"]
    # the floor: as_of below the highest day the document records is refused
    assert get(c, "/summary", "tok-ops", as_of="9").status_code == 422
    assert get(c, "/exposures", "tok-ops", as_of="9").status_code == 422
    assert get(c, "/summary", "tok-ops", as_of="10").json() == answers["reads"]["/summary"]
    # old releases require nothing; the quarter continues with requirements
    r = rel(c, "libz", "3.0.0", [req("web")], day=10)
    assert r.status_code == 201
    out = c.get("/_test/export").text
    assert c.post("/_test/import", content=out).status_code == 204
    assert get(c, "/summary", "tok-ops", as_of="9").status_code == 422   # carried floor
    a = answers["posts"][0]
    r = post(c, a["path"], a["body"], a["token"], key=a["key"])
    assert (r.status_code, r.json()) == (a["status"], a["response"])
