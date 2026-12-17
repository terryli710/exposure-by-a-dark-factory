"""Stage 4 "Late scans" and "Exposures over time" (rulings S1, S3, S10)."""
import pytest

from lib import OPS, SCAN, T1, err, ok, world
from lib4 import ALL, R, accept, amend, flag, withdraw
from model4 import W

V, S = "1.0.0", "1.2.0"     # vulnerable, safe for A1 = [None, 1.2.0)


def _start(api):
    w = W(api)
    w.rel("libz", V, 0)
    w.rel("libz", S, 0)
    w.adv("A1", "libz", [R(None, S)], 75, 1)
    return w


# ------------------------------------------------------------------ the window --------------------------------
def test_window_14_and_15(api):
    """"A scan's day may be up to 14 lower than the highest accepted day. Any lower is 409 stale_time." A late scan
    neither raises nor lowers the highest day."""
    ok(api.release("libz", V, 0))
    ok(api.release("libz", S, 30))
    err(api.scan("d1", {"libz": V}, 15), 409, "stale_time")
    err(api.scan("d1", {"libz": V}, 0), 409, "stale_time")
    assert api.deployment("d1")["last_scan_day"] is None
    ok(api.scan("d1", {"libz": V}, 16), 200)
    ok(api.scan("d2", {"libz": V}, 29), 200)
    ok(api.scan("d3", {"libz": V}, 30), 200)
    assert api.summary()["day"] == 30
    err(api.release("libz", "1.3.0", 29), 409, "stale_time")
    ok(api.scan("d1", {"libz": S}, 16), 200)        # the same low day again


def test_window_when_highest_below_15(api):
    """Up to 14 lower: with the highest day 10 every day from 0 is accepted for a scan."""
    ok(api.release("libz", V, 10))
    ok(api.scan("d1", {"libz": V}, 0), 200)
    ok(api.scan("d1", {"libz": V}, 9), 200)


def test_every_other_request_keeps_stale_time(api):
    """"Every other request keeps §3's rule": one day lower than the highest is 409 stale_time for each other kind."""
    ok(api.release("libz", V, 0))
    ok(api.advisory("A1", "libz", [R(None, S)], 75, 0))
    ok(api.scan("d1", {"libz": V}, 0))
    ok(api.release("libz", S, 20))
    err(api.release("libz", "1.3.0", 19), 409, "stale_time")
    err(api.advisory("A2", "libz", ALL, 50, 19), 409, "stale_time")
    err(amend(api, "A1", 19, severity=10), 409, "stale_time")
    err(withdraw(api, "A1", 19), 409, "stale_time")
    err(flag(api, "A1", 19), 409, "stale_time")
    err(flag(api, "A1", 19, since=0), 409, "stale_time")
    err(api.yank("libz", V, 19), 409, "stale_time")
    err(api.freeze("d1", 19, 25, 19), 409, "stale_time")
    err(api.change("d1", 19, criticality=2), 409, "stale_time")
    err(api.post("/tokens", OPS, {"team_id": "t1", "token": "t1-x", "day": 19}), 409, "stale_time")
    err(api.plan(19, 1), 409, "stale_time")
    err(accept(api, "d1", "A1", 30, 19), 409, "stale_time")
    err(accept(api, "d1", "A1", 30, 19, token=T1), 409, "stale_time")
    a = ok(api.get("/advisories/A1", OPS))["advisory"]
    assert a["severity"] == 75 and a["withdrawn_day"] is None and a["exploited_day"] is None
    assert api.exposures_all()[0]["accepted_until"] is None


def test_stale_scan_order(api):
    """§4 order: the body (duplicate package 422) before stale_time; stale_time before unknown_release (ruling D12);
    a scan inside the window with an unreleased version is 409 unknown_release."""
    ok(api.release("libz", V, 0))
    ok(api.release("libz", S, 30))
    err(api.scan("d1", [{"package": "libz", "version": V}, {"package": "libz", "version": V}], 10),
        422, "validation_failed")
    err(api.scan("d1", {"libz": "9.9.9"}, 10), 409, "stale_time")
    err(api.scan("d1", {"libz": "9.9.9"}, 20), 409, "unknown_release")
    err(api.scan("NOPE", {"libz": V}, 20), 404, "not_found")


def test_repeat_of_a_late_scan_before_stale(api):
    """§12 "A repeat is recognised before the stale_time check": a late scan repeated after the highest day moved 15 or
    more past it returns its first answer."""
    ok(api.release("libz", V, 0))
    ok(api.release("libz", S, 20))
    r1 = api.scan("d1", {"libz": V}, 10, key="ls-1")
    j1 = ok(r1, 200)
    ok(api.release("libz", "1.3.0", 40))
    r2 = api.scan("d1", {"libz": V}, 10, key="ls-1")
    assert (r2.status_code, r2.json()) == (200, j1)
    err(api.scan("d1", {"libz": S}, 10, key="ls-1"), 409, "idempotency_key_reuse")


# ------------------------------------------------------------------ what runs, last_scan_day ------------------
def test_late_scan_only_until_the_later_scan(api):
    """"A scan with a lower day than another scan of the same deployment changes what that deployment runs only until
    the later scan. last_scan_day is the highest day among the deployment's scans." (S4 of the reading.)"""
    w = _start(api)
    w.scan("d1", {"libz": V}, 10)
    j = w.scan("d1", {"libz": S}, 6)
    assert j["deployment"]["last_scan_day"] == 10
    assert j["deployment"]["packages"] == [{"ecosystem": "plain", "package": "libz", "version": V}]
    assert api.deployment("d1")["last_scan_day"] == 10
    assert api.deployment("d1", as_of=7)["last_scan_day"] == 6
    assert api.deployment("d1", as_of=7)["packages"][0]["version"] == S
    w.all_reads()


def test_late_scan_without_later_scan_is_what_runs_now(api):
    """A late scan with no later scan of that deployment is what it runs now; its exposures open on its day."""
    w = _start(api)
    w.scan("d1", {"libz": S}, 2)
    w.other(12)
    w.scan("d1", {"libz": V}, 5)
    e = api.exposures_all()
    assert [(x["deployment_id"], x["opened_day"], x["version"]) for x in e] == [("d1", 5, V)]
    assert api.deployment("d1")["last_scan_day"] == 5
    w.all_reads()


def test_split_a_run(api):
    """Reading S1: a safe late scan inside a vulnerable run splits it; the part after it is a new exposure opened on
    the later scan's day. "An exposure ... runs from the moment rule 2 starts to hold until the moment it stops."
    With known 7 the late scan (accepted after a request of day 10) is left out."""
    w = _start(api)
    w.scan("d1", {"libz": V}, 3)
    w.scan("d1", {"libz": V}, 10)
    assert api.exposures_all()[0]["opened_day"] == 3
    w.scan("d1", {"libz": S}, 6)
    assert [x["opened_day"] for x in api.exposures_all()] == [10]
    assert [x["opened_day"] for x in api.exposures_all(as_of=5)] == [3]
    assert api.exposures_all(as_of=7) == []
    w.all_reads()


def test_pull_the_start_earlier(api):
    """Reading S2: a vulnerable late scan before the first vulnerable scan moves opened_day (and fix_by) earlier."""
    w = _start(api)
    w.scan("d1", {"libz": S}, 2)
    w.scan("d1", {"libz": V}, 10)
    w.other(40)
    assert api.exposures_all()[0]["fix_by"] == 40
    w.scan("d1", {"libz": V}, 30)                   # a vulnerable scan inside the run: nothing moves
    assert api.exposures_all()[0]["opened_day"] == 10
    w.amend("A1", 40, severity=75)
    w.scan("d2", {"libz": V}, 27)
    w.scan("d2", {"libz": V}, 26)
    assert [(x["deployment_id"], x["opened_day"]) for x in api.exposures_all()] == [("d1", 10), ("d2", 26)]
    w.all_reads()


def test_pull_start_to_before_the_advisory(api):
    """Reading S3: "It covers nothing before its publication": a late scan older than the publication starts the
    exposure at the publication's moment (opened_day = published_day)."""
    w = W(api)
    w.rel("libz", V, 0)
    w.rel("libz", S, 0)
    w.adv("A1", "libz", [R(None, S)], 95, 8)
    w.scan("d1", {"libz": V}, 12)
    assert api.exposures_all()[0]["opened_day"] == 12
    w.scan("d1", {"libz": V}, 2)
    e = api.exposures_all()[0]
    assert (e["opened_day"], e["fix_by"], e["overdue"]) == (8, 15, False)
    w.all_reads()


def test_same_day_two_scans_make_two_runs(api):
    """Ruling S3 / reading S16: "requests with the same day by the order the service accepted them": scan safe then
    scan vulnerable on day 5 after a vulnerable run is a new exposure opened on day 5."""
    w = _start(api)
    w.scan("d1", {"libz": V}, 2)
    w.scan("d1", {"libz": S}, 5)
    w.scan("d1", {"libz": V}, 5)
    assert api.exposures_all()[0]["opened_day"] == 5
    w.scan("d2", {"libz": V}, 5)
    w.scan("d2", {"libz": S}, 5)
    assert [x["deployment_id"] for x in api.exposures_all()] == ["d1"]
    w.other(9)
    w.scan("d3", {"libz": V}, 7)
    w.scan("d3", {"libz": S}, 7)
    w.scan("d3", {"libz": V}, 8)
    w.all_reads()


def test_late_scan_before_an_amendment_uses_old_ranges(api):
    """"An advisory has, at a moment, the ranges and severity of its last amendment up to that moment": a late scan of
    a day before an amendment is judged by the ranges then; severity on the day read gives fix_by."""
    w = _start(api)
    w.rel("libz", "1.1.0", 1)
    w.other(10)
    w.amend("A1", 10, ranges=[R(None, "1.1.0")], severity=95)   # from day 10, 1.0.0 only
    w.scan("d1", {"libz": "1.1.0"}, 4)        # inside the old ranges on day 4; outside from day 10
    w.scan("d2", {"libz": V}, 4)              # inside both: one run from 4
    assert [(x["deployment_id"], x["opened_day"], x["fix_by"]) for x in api.exposures_all()] == [("d2", 4, 11)]
    assert [(x["deployment_id"], x["fix_by"]) for x in api.exposures_all(as_of=9)] == [("d1", 34), ("d2", 34)]
    w.all_reads()


def test_late_scan_does_not_change_summary_now(api):
    """Reading S4: a late scan older than the deployment's last scan changes nothing now."""
    w = _start(api)
    w.scan("d1", {"libz": V}, 3)
    w.scan("d1", {"libz": V}, 10)
    before = (api.exposures_all(), api.summary(), api.deployment("d1"))
    w.scan("d1", {"libz": S}, 8)
    w.scan("d1", [], 9)
    assert [x["opened_day"] for x in api.exposures_all()] == [10]
    assert api.summary() == before[1] and api.deployment("d1") == before[2]
    w.all_reads()


def test_late_scan_keeps_section_8(api):
    """Late scans keep §8: an empty list means it runs nothing; ecosystem entries; unchanged lists still count."""
    w = _start(api)
    w.rel(("heron", "hlib"), "1.0", 1)
    w.adv("H1", ("heron", "hlib"), [R(None, "2.0")], 60, 1)
    w.scan("d1", {"libz": V, ("heron", "hlib"): "1.0"}, 3)
    w.other(10)
    w.scan("d2", {("heron", "hlib"): "1.0"}, 6)
    w.scan("d1", [], 8)
    w.scan("d1", {"libz": V, ("heron", "hlib"): "1.0"}, 9)
    assert api.deployment("d1")["last_scan_day"] == 9
    w.all_reads()


def test_plan_uses_what_runs_now(api):
    """Rule 1 with late scans: a plan works on what each deployment runs now (the later scan), and on what a late scan
    with no later scan reported (rule 4 owes the upgrade)."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    ok(api.release("libz", "2.1.0", 0))
    ok(api.advisory("A1", "libz", [R("2.0.0", "2.1.0")], 80, 1))
    ok(api.scan("d2", {"libz": "2.0.0"}, 8))
    ok(api.release("libz", "0.9.0", 10))
    ok(api.scan("d2", {"libz": "1.0.0"}, 5))      # before the day-8 scan: d2 still runs 2.0.0
    p = ok(api.plan(10, 1), 201)["plan"]
    assert p["upgrades"] == [{"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": "2.1.0"}]
    ok(api.scan("d2", {"libz": "1.0.0"}, 11))
    ok(api.release("libz", "0.9.1", 13))
    ok(api.scan("d2", {"libz": "2.0.0"}, 12))     # no later scan: d2 runs 2.0.0 again
    p = ok(api.plan(13, 1), 201)["plan"]
    assert p["upgrades"] == [{"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": "2.1.0"}]


def test_team_reads_see_late_scans(api):
    """Teams read their own deployments' exposures with as_of as before; a late scan is shown to the owner only."""
    w = _start(api)
    w.scan("d3", {"libz": S}, 2)
    w.other(10)
    w.scan("d3", {"libz": V}, 6)
    assert api.exposures_all(token=T1) == []
    t2 = api.exposures_all(token="team2-tok", as_of=7)
    assert [(x["deployment_id"], x["opened_day"]) for x in t2] == [("d3", 6)]
    err(api.get("/deployments/d3", T1), 404, "not_found")
    err(api.post("/deployments/d1/scans", OPS, {"day": 9, "packages": []}), 403, "forbidden")
    assert SCAN
