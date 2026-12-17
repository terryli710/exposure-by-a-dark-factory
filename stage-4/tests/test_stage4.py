"""Stage-4 behaviour over HTTP: amendments and withdrawals, late exploits, exposures over
time, late scans, reading what was known, accepted risk, stage-3 import. Same service as
test_api.py (EXPOSURE_URL)."""
import json
import os

from test_api import c, code, get, post  # noqa: F401  (c is a fixture)
from test_stage3 import adv, every_day, plan, rel, scan

HERE = os.path.dirname(os.path.abspath(__file__))
F, S, O, T1, T2 = "tok-feed", "tok-scan", "tok-ops", "tok-t1", "tok-t2"


def amend(c, adv_id, body, key=None):
    return post(c, f"/advisories/{adv_id}/amendments", body, F, key=key)


def withdraw(c, adv_id, day, key=None):
    return post(c, f"/advisories/{adv_id}/withdrawal", {"day": day}, F, key=key)


def flag(c, adv_id, day, since=None):
    body = {"day": day} if since is None else {"day": day, "since": since}
    return post(c, f"/advisories/{adv_id}/exploited", body, F)


def accept(c, dep, adv_id, until, day, tok=O, key=None):
    return post(c, "/acceptances", {"deployment_id": dep, "advisory_id": adv_id,
                                    "until": until, "day": day}, tok, key=key)


def exposures(c, **params):
    return get(c, "/exposures", O, **params).json()["exposures"]


def pairs(c, **params):
    return [(e["deployment_id"], e["advisory_id"], e["opened_day"]) for e in exposures(c, **params)]


def summary(c, **params):
    return get(c, "/summary", O, **params).json()


def libz(c):
    for v in ("1.0.0", "1.1.0", "1.2.0", "2.0.0"):
        assert rel(c, "libz", v).status_code == 201


# ---- amendments and withdrawals ------------------------------------------------------
def test_amendment_changes_ranges_and_severity_from_its_day(c):
    libz(c)
    assert scan(c, "d1", [("libz", "1.1.0")], day=1).status_code == 200
    assert scan(c, "d2", [("libz", "1.2.0")], day=1).status_code == 200
    r = adv(c, "A1", "libz", "1.2.0", day=2, severity=50)
    assert r.json()["advisory"]["amended_day"] is None
    assert r.json()["advisory"]["withdrawn_day"] is None
    assert pairs(c) == [("d1", "A1", 2)]
    assert exposures(c)[0]["fix_by"] == 92
    r = amend(c, "A1", {"day": 5, "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                        "severity": 95})
    assert r.status_code == 200, r.text
    a = r.json()["advisory"]
    assert (a["ranges"], a["severity"], a["amended_day"], a["withdrawn_day"]) == (
        [{"introduced": None, "fixed": "2.0.0"}], 95, 5, None)
    # d2 runs 1.2.0: exposed from the amendment's day; d1 keeps its run (fix_by moves)
    assert pairs(c) == [("d1", "A1", 2), ("d2", "A1", 5)]
    assert [e["fix_by"] for e in exposures(c)] == [9, 12]
    # the past before the amendment: old ranges, old severity (rulings S2)
    assert pairs(c, as_of="4") == [("d1", "A1", 2)]
    assert exposures(c, as_of="4")[0]["fix_by"] == 92
    assert get(c, "/advisories/A1", O).json()["advisory"]["severity"] == 95
    # severity alone; ranges alone
    r = amend(c, "A1", {"day": 6, "severity": 10})
    assert r.json()["advisory"]["ranges"] == [{"introduced": None, "fixed": "2.0.0"}]
    r = amend(c, "A1", {"day": 7, "ranges": [{"introduced": "1.2.0", "fixed": "2.0.0"}]})
    assert r.json()["advisory"]["severity"] == 10
    assert r.json()["advisory"]["amended_day"] == 7
    assert pairs(c) == [("d2", "A1", 5)]
    assert pairs(c, as_of="6") == [("d1", "A1", 2), ("d2", "A1", 5)]


def test_amendment_validation_and_order(c):
    libz(c)
    adv(c, "A1", "libz", "1.2.0", day=2)
    for body in ({"day": 3}, {"day": 3, "severity": 101}, {"day": 3, "severity": "9"},
                 {"day": 3, "ranges": []}, {"day": 3, "ranges": [{"introduced": "x", "fixed": None}]},
                 {"day": 3, "severity": 5, "likelihood": 3}, {"severity": 5}, [], None):
        assert code(amend(c, "A1", body)) == "validation_failed", body
    # unknown advisory is 404 before the body and before stale_time (S13 corrected)
    assert code(amend(c, "NOPE", {"day": 3})) == "not_found"
    assert code(amend(c, "NOPE", {"day": 0, "severity": 3})) == "not_found"
    assert code(withdraw(c, "NOPE", 0)) == "not_found"
    assert code(post(c, "/advisories/A1/amendments", {"day": 3, "severity": 3}, O)) == "forbidden"
    assert code(amend(c, "A1", {"day": 1, "severity": 3})) == "stale_time"
    # idempotent (§12)
    r1 = amend(c, "A1", {"day": 3, "severity": 70}, key="am1")
    r2 = amend(c, "A1", {"day": 3, "severity": 70}, key="am1")
    assert r1.status_code == r2.status_code == 200 and r1.json() == r2.json()
    assert code(amend(c, "A1", {"day": 3, "severity": 71}, key="am1")) == "idempotency_key_reuse"


def test_withdrawal(c):
    libz(c)
    scan(c, "d1", [("libz", "1.1.0")], day=1)
    adv(c, "A1", "libz", "1.2.0", day=2)
    assert code(withdraw(c, "A1", 1)) == "stale_time"
    assert code(post(c, "/advisories/A1/withdrawal", {"day": 4, "x": 1}, F)) == "validation_failed"
    r = withdraw(c, "A1", 4, key="w1")
    assert r.status_code == 200
    assert r.json()["advisory"]["withdrawn_day"] == 4
    assert withdraw(c, "A1", 4, key="w1").json() == r.json()       # same key: same answer
    assert pairs(c) == []
    assert pairs(c, as_of="3") == [("d1", "A1", 2)]
    assert code(withdraw(c, "A1", 5)) == "withdrawn"
    assert code(amend(c, "A1", {"day": 5, "severity": 3})) == "withdrawn"
    assert code(flag(c, "A1", 5)) == "withdrawn"
    # a later scan of a covered version opens nothing (the advisory exposes nothing)
    scan(c, "d2", [("libz", "1.0.0")], day=6)
    assert pairs(c) == []
    # acceptance of a withdrawn advisory: no open exposure (S7)
    assert code(accept(c, "d1", "A1", 9, 6)) == "not_exposed"
    assert get(c, "/advisories/A1", O).json()["advisory"]["withdrawn_day"] == 4


# ---- late exploits -------------------------------------------------------------------
def test_flag_since(c):
    libz(c)
    scan(c, "d1", [("libz", "1.1.0")], day=1)
    adv(c, "A1", "libz", "1.2.0", day=20)
    adv(c, "A2", "libz", "2.0.0", day=20)
    for since in (-1, 31, "3", 2.5, None, True):
        assert code(post(c, "/advisories/A1/exploited", {"day": 30, "since": since}, F)) == "validation_failed", since
    assert code(flag(c, "A1", 30, since=19)) == "before_publication"
    r = flag(c, "A1", 30, since=24)
    assert r.status_code == 200
    assert r.json()["advisory"]["exploited_day"] == 24
    assert code(flag(c, "A1", 31, since=25)) == "already_exploited"
    assert flag(c, "A2", 31, since=31).json()["advisory"]["exploited_day"] == 31
    # S14: the past as known now shows it from since on; known before the flag does not
    by_day = {d: {e["advisory_id"]: e["exploited"] for e in exposures(c, as_of=str(d))}
              for d in (23, 24, 29)}
    assert by_day == {23: {"A1": False, "A2": False}, 24: {"A1": True, "A2": False},
                      29: {"A1": True, "A2": False}}
    assert summary(c, as_of="24")["exploited_open"] == 1
    assert summary(c, as_of="24", known="29")["exploited_open"] == 0
    assert summary(c, as_of="24", known="30")["exploited_open"] == 1
    assert [e["exploited"] for e in exposures(c, as_of="25", known="29")] == [False, False]
    s, k = summary(c, as_of="24"), summary(c, as_of="24", known="29")
    assert s["risk"] == 10 * 3 * 50 + 3 * 50 and k["risk"] == 2 * 3 * 50


# ---- exposures over time, late scans ---------------------------------------------------
def test_late_scan_changes_only_until_the_later_scan(c):
    libz(c)
    adv(c, "A1", "libz", "1.2.0", day=0)
    scan(c, "d1", [("libz", "2.0.0")], day=0)
    scan(c, "d1", [("libz", "2.0.0")], day=20)
    assert pairs(c) == []
    # 14 lower is allowed, 15 lower is stale (scans only)
    assert code(scan(c, "d1", [("libz", "1.1.0")], day=5)) == "stale_time"
    r = scan(c, "d1", [("libz", "1.1.0")], day=6)
    assert r.status_code == 200
    assert r.json()["deployment"]["last_scan_day"] == 20
    assert r.json()["deployment"]["packages"][0]["version"] == "2.0.0"
    assert pairs(c) == []                                   # now: still 2.0.0
    assert pairs(c, as_of="6") == [("d1", "A1", 6)]
    assert pairs(c, as_of="19") == [("d1", "A1", 6)]
    assert pairs(c, as_of="20") == []
    assert summary(c, as_of="10")["open_exposures"] == 1
    d = get(c, "/deployments/d1", O, as_of="7").json()["deployment"]
    assert (d["last_scan_day"], d["packages"][0]["version"]) == (6, "1.1.0")
    assert get(c, "/deployments/d1", O).json()["deployment"]["last_scan_day"] == 20
    # other kinds keep §3
    assert code(rel(c, "libz", "3.0.0", day=19)) == "stale_time"


def test_late_scan_after_the_latest_scan_changes_now(c):
    libz(c)
    adv(c, "A1", "libz", "1.2.0", day=0)
    scan(c, "d1", [("libz", "2.0.0")], day=1)
    scan(c, "d2", [("libz", "1.0.0")], day=20)
    r = scan(c, "d1", [("libz", "1.0.0")], day=12)        # later than d1's own scans
    assert r.json()["deployment"]["last_scan_day"] == 12
    assert pairs(c) == [("d1", "A1", 12), ("d2", "A1", 20)]
    assert exposures(c)[0]["fix_by"] == 12 + 90


def test_late_scan_moves_and_splits_runs(c):
    libz(c)
    adv(c, "A1", "libz", "1.2.0", day=0)
    scan(c, "d1", [("libz", "1.0.0")], day=2)
    scan(c, "d1", [("libz", "2.0.0")], day=8)
    scan(c, "d1", [("libz", "1.0.0")], day=10)
    assert pairs(c) == [("d1", "A1", 10)]
    # a late covered scan on day 9: the exposure now opened on day 9
    scan(c, "d1", [("libz", "1.1.0")], day=9)
    assert pairs(c) == [("d1", "A1", 9)]
    # one on day 8 after the safe one: safe then vulnerable on one day is a new run (S3)
    scan(c, "d1", [("libz", "1.1.0")], day=8)
    assert pairs(c) == [("d1", "A1", 8)]
    assert pairs(c, as_of="7") == [("d1", "A1", 2)]
    # a late safe scan splits the first run
    scan(c, "d1", [("libz", "2.0.0")], day=5)
    assert pairs(c, as_of="4") == [("d1", "A1", 2)]
    assert pairs(c, as_of="5") == []
    assert pairs(c, as_of="8") == [("d1", "A1", 8)]
    assert pairs(c) == [("d1", "A1", 8)]


def test_same_day_safe_then_vulnerable_is_a_new_exposure(c):
    libz(c)
    adv(c, "A1", "libz", "1.2.0", day=0)
    scan(c, "d1", [("libz", "1.0.0")], day=3)
    scan(c, "d1", [("libz", "2.0.0")], day=7)
    scan(c, "d1", [("libz", "1.0.0")], day=7)
    assert pairs(c) == [("d1", "A1", 7)]


def test_late_scan_before_publication_opens_at_publication(c):
    libz(c)
    scan(c, "d1", [("libz", "2.0.0")], day=0)
    adv(c, "A1", "libz", "1.2.0", day=10)
    scan(c, "d1", [("libz", "2.0.0")], day=12)
    scan(c, "d1", [("libz", "1.0.0")], day=4)               # late, before publication
    assert pairs(c, as_of="9") == []
    assert pairs(c, as_of="10") == [("d1", "A1", 10)]
    assert pairs(c, as_of="11") == [("d1", "A1", 10)]
    assert pairs(c) == []


def test_late_scan_refused_never_counts(c):
    libz(c)
    scan(c, "d1", [("libz", "2.0.0")], day=30)
    assert code(scan(c, "d1", [("libz", "9.0.0")], day=20)) == "unknown_release"
    assert get(c, "/deployments/d1", O, as_of="25").json()["deployment"]["last_scan_day"] is None


# ---- reading what was known ------------------------------------------------------------
def test_known_validation(c):
    libz(c)
    scan(c, "d1", [("libz", "1.0.0")], day=10)
    for path in ("/exposures", "/summary"):
        for params in ({"known": "5"}, {"as_of": "6", "known": "5"},
                       {"as_of": "6", "known": "11"}, {"as_of": "6", "known": "x"},
                       {"as_of": "6", "known": "07"}, {"as_of": "6", "known": ""}):
            assert code(get(c, path, O, **params)) == "validation_failed", (path, params)
        assert get(c, path, O, as_of="6", known="10").status_code == 200
        assert get(c, path, O, as_of="6", known="6").status_code == 200
    # as_of is checked first: both wrong -> 422 either way; known ignored on deployments (S11)
    assert get(c, "/deployments/d1", O, as_of="6", known="1").status_code == 200


def test_known_leaves_out_later_requests(c):
    libz(c)
    adv(c, "A1", "libz", "1.2.0", day=0)
    scan(c, "d1", [("libz", "2.0.0")], day=0)
    scan(c, "d2", [("libz", "2.0.0")], day=10)
    scan(c, "d1", [("libz", "2.0.0")], day=12)
    scan(c, "d1", [("libz", "1.0.0")], day=5)               # late: accepted after day 12
    assert pairs(c, as_of="8") == [("d1", "A1", 5)]
    assert pairs(c, as_of="8", known="11") == []            # before day 12 was accepted
    assert pairs(c, as_of="8", known="12") == [("d1", "A1", 5)]
    assert summary(c, as_of="8", known="11")["open_exposures"] == 0
    assert summary(c, as_of="8", known="12")["open_exposures"] == 1
    assert summary(c, as_of="8")["open_exposures"] == 1
    # a scan on the same day as the read, accepted after a request with a higher day
    scan(c, "d2", [("libz", "1.1.0")], day=13)
    scan(c, "d2", [("libz", "1.0.0")], day=10)              # late
    assert pairs(c, as_of="10", known="12") == [("d1", "A1", 5)]
    assert pairs(c, as_of="10", known="13") == [("d1", "A1", 5), ("d2", "A1", 10)]
    assert pairs(c, as_of="10") == [("d1", "A1", 5), ("d2", "A1", 10)]
    # as known at the highest day: the same as without known
    assert pairs(c, as_of="12", known="13") == pairs(c, as_of="12")


def test_known_version_is_the_one_known_then(c):
    libz(c)
    adv(c, "A1", "libz", "2.0.0", day=0)
    scan(c, "d1", [("libz", "1.0.0")], day=2)
    scan(c, "d2", [("libz", "1.0.0")], day=9)
    scan(c, "d1", [("libz", "1.1.0")], day=4)               # late
    assert [e["version"] for e in exposures(c, as_of="5")] == ["1.1.0"]
    assert [e["version"] for e in exposures(c, as_of="5", known="8")] == ["1.0.0"]
    assert [e["opened_day"] for e in exposures(c, as_of="5", known="8")] == [2]


# ---- accepted risk ------------------------------------------------------------------------
def test_acceptance(c):
    libz(c)
    scan(c, "d1", [("libz", "1.0.0")], day=0)
    scan(c, "d2", [("libz", "1.0.0")], day=0)
    adv(c, "A1", "libz", "1.2.0", day=0, severity=95)       # fix_by 7
    r = accept(c, "d1", "A1", 12, 3, tok=T1, key="ac1")
    assert r.status_code == 201
    assert r.json() == {"acceptance": {"deployment_id": "d1", "advisory_id": "A1",
                                       "from": 3, "until": 12}}
    assert accept(c, "d1", "A1", 12, 3, tok=T1, key="ac1").json() == r.json()
    assert code(accept(c, "d1", "A1", 13, 3, tok=T1, key="ac1")) == "idempotency_key_reuse"
    # checks
    assert code(accept(c, "d1", "A1", 2, 3)) == "validation_failed"
    assert code(post(c, "/acceptances", {"deployment_id": "d1", "advisory_id": "A1",
                                          "day": 3}, O)) == "validation_failed"
    assert code(accept(c, "d2", "A1", 9, 3, tok=T1)) == "not_found"
    assert code(accept(c, "dx", "A1", 9, 3)) == "not_found"
    assert code(accept(c, "d1", "ZZ", 9, 3)) == "not_exposed"
    assert code(accept(c, "d3", "A1", 9, 3)) == "not_exposed"
    assert code(accept(c, "d1", "A1", 9, 2)) == "stale_time"
    assert code(accept(c, "dx", "A1", 9, 2)) == "stale_time"   # stale before 404 (S13)
    assert code(post(c, "/acceptances", {"deployment_id": "d1", "advisory_id": "A1",
                                          "until": 9, "day": 3}, F)) == "forbidden"
    accept(c, "d1", "A1", 9, 3)                                    # a shorter one too
    scan(c, "d3", [("libz", "2.0.0")], day=10)
    ex = {e["deployment_id"]: e for e in exposures(c)}
    assert ex["d1"]["accepted_until"] == 12 and ex["d1"]["overdue"] is False
    assert ex["d2"]["accepted_until"] is None and ex["d2"]["overdue"] is True
    s = summary(c)
    assert (s["open_exposures"], s["overdue"], s["risk"]) == (2, 1, 5 * 95 * 5)
    assert [e["accepted_until"] for e in exposures(c, as_of="2")] == [None, None]
    assert summary(c, as_of="8")["overdue"] == 1
    # after until: overdue again
    scan(c, "d3", [("libz", "2.0.0")], day=13)
    ex = {e["deployment_id"]: e for e in exposures(c)}
    assert ex["d1"]["accepted_until"] is None and ex["d1"]["overdue"] is True
    assert exposures(c, as_of="12")[0]["accepted_until"] == 12


def test_acceptance_attaches_to_the_pair(c):
    libz(c)
    adv(c, "A1", "libz", "1.2.0", day=0)
    scan(c, "d1", [("libz", "1.0.0")], day=1)
    accept(c, "d1", "A1", 30, 2)
    scan(c, "d1", [("libz", "2.0.0")], day=3)
    assert code(accept(c, "d1", "A1", 30, 3)) == "not_exposed"
    scan(c, "d1", [("libz", "1.1.0")], day=4)                     # a new exposure
    assert exposures(c)[0]["accepted_until"] == 30
    assert exposures(c)[0]["opened_day"] == 4


def test_plan_leaves_accepted_exposures_out(c):
    libz(c)
    every_day(c, 0)
    scan(c, "d1", [("libz", "1.0.0")], day=0)
    scan(c, "d2", [("libz", "1.0.0")], day=0)
    adv(c, "A1", "libz", "1.2.0", day=0, severity=80)
    accept(c, "d2", "A1", 5, 1)
    ups = plan(c, 2, 5)
    assert any(u[0] == "d1" for u in ups)
    ups = plan(c, 6, 5)                                            # acceptance over
    assert any(u[0] == "d2" for u in ups)


# ---- import of a stage-3 export ----------------------------------------------------------
def test_stage3_import_replays_old_responses(c):
    """The fixture was exported by the accepted stage-3 service (c609a23); the responses
    beside it are what that service answered (fixtures/make_stage3_fixture.py)."""
    with open(os.path.join(HERE, "fixtures", "stage3-export.json")) as f:
        doc = json.load(f)
    with open(os.path.join(HERE, "fixtures", "stage3-responses.json")) as f:
        answers = json.load(f)
    assert c.post("/_test/import", json=doc).status_code == 204
    for a in answers["posts"]:
        r = post(c, a["path"], a["body"], a["token"], key=a["key"])
        assert (r.status_code, r.json()) == (a["status"], a["response"]), a["key"]
    for path, want in answers["reads"].items():
        p, _, q = path.partition("?")
        got = get(c, p, O, **dict([q.split("=")]) if q else {}).json()
        for e in got.get("exposures", ()):
            assert e.pop("accepted_until") is None
        assert got == want, path
    # floors: scans before the document's highest day (10), known below it
    assert code(scan(c, "d1", [("libz", "2.0.0")], day=9)) == "stale_time"
    assert get(c, "/summary", O, as_of="3").status_code == 200       # stage 3 kept history
    assert code(get(c, "/summary", O, as_of="3", known="9")) == "validation_failed"
    assert get(c, "/summary", O, as_of="3", known="10").json() == answers["reads"]["/summary?as_of=3"]
    assert scan(c, "d1", [("libz", "2.0.0")], day=10).status_code == 200
    # once the quarter moves on, late scans are allowed down to the floor only
    assert scan(c, "d2", [("libz", "2.0.0")], day=20).status_code == 200
    assert code(scan(c, "d1", [("libz", "2.0.0")], day=9)) == "stale_time"
    assert scan(c, "d1", [("libz", "1.0.0")], day=10).status_code == 200
    # an exported stage-4 document keeps the floors
    doc4 = c.get("/_test/export").json()
    assert doc4["format"] == "exposure-export-4"
    assert c.post("/_test/import", json=doc4).status_code == 204
    assert code(scan(c, "d1", [("libz", "2.0.0")], day=9)) == "stale_time"
    assert code(get(c, "/summary", O, as_of="3", known="9")) == "validation_failed"


def test_export_import_keeps_stage4_history(c):
    libz(c)
    adv(c, "A1", "libz", "1.2.0", day=0)
    scan(c, "d1", [("libz", "2.0.0")], day=0)
    scan(c, "d2", [("libz", "1.0.0")], day=12)
    scan(c, "d1", [("libz", "1.0.0")], day=5)
    amend(c, "A1", {"day": 13, "severity": 91})
    flag(c, "A1", 14, since=3)
    accept(c, "d2", "A1", 20, 14)
    reads = [get(c, p, O, **q).json() for p in ("/exposures", "/summary")
             for q in ({}, {"as_of": "8"}, {"as_of": "8", "known": "11"}, {"as_of": "13"})]
    doc = c.get("/_test/export").text
    assert c.post("/_test/reset", json={"teams": [], "deployments": [], "feed_token": "f",
                                         "scanner_token": "s", "ops_token": "o"}).status_code == 204
    assert c.post("/_test/import", content=json.dumps(json.loads(doc), indent=1)).status_code == 204
    again = [get(c, p, O, **q).json() for p in ("/exposures", "/summary")
             for q in ({}, {"as_of": "8"}, {"as_of": "8", "known": "11"}, {"as_of": "13"})]
    assert again == reads
    # no floor of its own: a late scan is still allowed
    assert scan(c, "d1", [("libz", "2.0.0")], day=1).status_code == 200


# ---- operations screen notes (stage-4 fix: lead's screen notes 2 to 4) ----------------
def test_dashboard_notes_amended_withdrawn_and_closing_version(c):
    libz(c)
    scan(c, "d1", [("libz", "1.1.0")], day=1)
    adv(c, "A1", "libz", "1.2.0", day=2)
    n = get(c, "/dashboard/notes", O).json()
    assert n == {"amended": {}, "withdrawn": 0, "closing": {"d1/A1": "1.2.0"}}
    amend(c, "A1", {"day": 5, "ranges": [{"introduced": None, "fixed": "2.0.0"}]})
    adv(c, "A2", "libz", "1.2.0", day=6)
    withdraw(c, "A2", 7)
    n = get(c, "/dashboard/notes", O).json()
    # the amended ranges: 1.2.0 is still covered, 2.0.0 closes it
    assert n == {"amended": {"A1": 5}, "withdrawn": 1, "closing": {"d1/A1": "2.0.0"}}
    assert code(get(c, "/dashboard/notes", T1)) == "forbidden"


def test_dashboard_notes_no_fixed_release_is_null(c):
    assert rel(c, "libz", "1.0.0").status_code == 201
    scan(c, "d1", [("libz", "1.0.0")], day=1)
    adv(c, "A1", "libz", None, day=2)
    assert get(c, "/dashboard/notes", O).json()["closing"] == {"d1/A1": None}


def test_dashboard_page_plain_error_words_and_phone_order(c):
    page = get(c, "/dashboard", O).text
    assert "the service did not answer." in page
    assert '"trend" "filt" "urg" "list"' in page
    assert "amended day " in page and " withdrawn (fleet)" in page and "Move " in page


def test_dashboard_withdrawn_count_reads_the_integer_the_page_gets_as_text(c):
    # regression (auditor note on 4ee6748, dash_withdrawn): the page's reader hands every
    # integer over as a string, so a check for a JSON number never drew the count
    page = get(c, "/dashboard", O).text
    assert 'typeof notes.withdrawn === "number"' not in page
    assert "String(notes.withdrawn)" in page


def test_dashboard_shows_the_withdrawn_count_in_a_browser(c):
    import pytest
    sync_api = pytest.importorskip("playwright.sync_api")
    from test_api import URL
    libz(c)
    scan(c, "d1", [("libz", "1.1.0")], day=1)
    adv(c, "A1", "libz", "1.2.0", day=2)
    adv(c, "A2", "libz", "1.2.0", day=3)
    withdraw(c, "A2", 4)
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:      # no browser on this machine
            pytest.skip("no browser: " + str(e)[:80])
        try:
            for w in (375, 1280):
                pg = b.new_page(viewport={"width": w, "height": 812})
                pg.goto(URL + "/dashboard")
                pg.fill("[data-testid=dashboard-token]", O)
                pg.click("[data-testid=dashboard-open]")
                pg.wait_for_function("document.getElementById('counts').textContent.length > 0")
                assert "1 advisory withdrawn (fleet)" in pg.inner_text("#counts")
        finally:
            b.close()
