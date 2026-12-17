"""Stage 4 "Accepted risk", rule 4 with acceptances, and "Upgrades that fail" (rulings S7, S8, S9, S13)."""
import pytest

from lib import FEED, OPS, SCAN, T1, T2, err, ok
from lib4 import ALL, R, accept, withdraw
from model4 import W, exposures_known

V, S = "1.0.0", "1.2.0"


def _start(api):
    w = W(api)
    w.rel("libz", V, 0)
    w.rel("libz", S, 0)
    w.adv("A1", "libz", [R(None, S)], 95, 1)      # fix_by = opened + 7
    w.scan("d1", {"libz": V}, 2)                  # d1 (t1, criticality 3, windows 0 and 3) opened 2, fix_by 9
    w.scan("d3", {"libz": V}, 2)                  # d3 (t2)
    return w


# ------------------------------------------------------------------ callers, body, order ----------------------
def test_callers(api):
    """"POST /acceptances  team (own deployments), ops": feed and scanner are 403; no or unknown token 401; another
    team's deployment is 404 to a team."""
    _start(api)
    for tok in (FEED, SCAN):
        err(accept(api, "d1", "A1", 10, 2, token=tok), 403, "forbidden")
    err(accept(api, "d1", "A1", 10, 2, token=None), 401, "unauthenticated")
    err(accept(api, "d1", "A1", 10, 2, token="nope-tok"), 401, "unauthenticated")
    err(accept(api, "d3", "A1", 10, 2, token=T1), 404, "not_found")
    assert api.exposures_all()[1]["accepted_until"] is None
    ok(accept(api, "d1", "A1", 10, 2, token=T1), 201)
    ok(accept(api, "d3", "A1", 10, 2, token=T2), 201)
    ok(accept(api, "d3", "A1", 11, 2, token=OPS), 201)


BAD = {
    "until<day": {"deployment_id": "d1", "advisory_id": "A1", "until": 2, "day": 3},
    "no-until": {"deployment_id": "d1", "advisory_id": "A1", "day": 3},
    "no-day": {"deployment_id": "d1", "advisory_id": "A1", "until": 9},
    "no-dep": {"advisory_id": "A1", "until": 9, "day": 3},
    "no-adv": {"deployment_id": "d1", "until": 9, "day": 3},
    "until-str": {"deployment_id": "d1", "advisory_id": "A1", "until": "9", "day": 3},
    "until-float": {"deployment_id": "d1", "advisory_id": "A1", "until": 9.5, "day": 3},
    "until-neg": {"deployment_id": "d1", "advisory_id": "A1", "until": -1, "day": 3},
    "day-neg": {"deployment_id": "d1", "advisory_id": "A1", "until": 9, "day": -1},
    "day-bool": {"deployment_id": "d1", "advisory_id": "A1", "until": 9, "day": True},
    "dep-int": {"deployment_id": 1, "advisory_id": "A1", "until": 9, "day": 3},
    "adv-null": {"deployment_id": "d1", "advisory_id": None, "until": 9, "day": 3},
    "extra-from": {"deployment_id": "d1", "advisory_id": "A1", "until": 9, "day": 3, "from": 3},
    "extra-x": {"deployment_id": "d1", "advisory_id": "A1", "until": 9, "day": 3, "x": 1},
    "list": [],
}


@pytest.mark.parametrize("name", sorted(BAD))
def test_bad_body_is_422(api, name):
    """"until is a day, at least day." §4: missing field, wrong type, out of range, unnamed field → 422; also before the
    key and stale_time (ruling S13)."""
    _start(api)
    err(api.post("/acceptances", OPS, BAD[name]), 422, "validation_failed")
    err(api.post("/acceptances", OPS, BAD[name], key=None), 422, "validation_failed")
    assert api.exposures_all()[0]["accepted_until"] is None


@pytest.mark.parametrize("key", [None, "", "x" * 201])
def test_key_required(api, key):
    """"An acceptance is idempotent as in §12": a missing or invalid Idempotency-Key is 422."""
    _start(api)
    err(accept(api, "d1", "A1", 9, 2, key=key), 422, "validation_failed")


def test_answer_and_until_equal_day(api):
    """"→ 201 {"acceptance": {"deployment_id", "advisory_id", "from": <day>, "until"}}"; until = day is allowed."""
    _start(api)
    j = ok(accept(api, "d1", "A1", 2, 2), 201)
    assert j == {"acceptance": {"deployment_id": "d1", "advisory_id": "A1", "from": 2, "until": 2}}


def test_refusals_and_order(api):
    """"An unknown deployment, or another team's to a team, is 404 not_found. An advisory to which the deployment has
    no open exposure, including an unknown one, is 409 not_exposed." Order (S13): stale_time, then 404, then 409.
    Ruling S7: a withdrawn advisory is 409 not_exposed."""
    w = _start(api)
    w.rel("libq", V, 2)
    w.adv("Q1", "libq", ALL, 50, 2)                 # nobody runs libq
    w.adv("A9", "libz", ALL, 50, 2)
    w.scan("d2", {"libz": S}, 2)
    err(accept(api, "NOPE", "A1", 9, 2), 404, "not_found")
    err(accept(api, "NOPE", "NOPE", 9, 2), 404, "not_found")
    err(accept(api, "d1", "NOPE", 9, 2), 409, "not_exposed")
    err(accept(api, "d1", "Q1", 9, 2), 409, "not_exposed")
    err(accept(api, "d2", "A1", 9, 2), 409, "not_exposed")       # d2 runs a safe version
    err(accept(api, "d2", "A1", 9, 2, token=T1), 409, "not_exposed")
    err(accept(api, "d3", "NOPE", 9, 2, token=T1), 404, "not_found")
    w.withdraw("A9", 3)
    err(accept(api, "d1", "A9", 9, 3), 409, "not_exposed")
    w.other(6)
    err(accept(api, "NOPE", "A1", 9, 5), 409, "stale_time")
    err(accept(api, "d1", "NOPE", 9, 5), 409, "stale_time")
    w.scan("d1", {"libz": S}, 6)                    # closed now
    err(accept(api, "d1", "A1", 9, 6), 409, "not_exposed")
    w.scan("d1", {"libz": V}, 3)                    # a late scan: still closed now
    err(accept(api, "d1", "A1", 9, 6), 409, "not_exposed")
    w.all_reads()


def test_idempotent(api):
    """"An acceptance is idempotent as in §12": the same key and body repeat the first answer (a remembered 404 and
    409 too, also after the exposure opened); another body with the key is 409 idempotency_key_reuse."""
    w = _start(api)
    j = ok(accept(api, "d1", "A1", 9, 2, key="ac-1"), 201)
    r = accept(api, "d1", "A1", 9, 2, key="ac-1")
    assert (r.status_code, r.json()) == (201, j)
    err(accept(api, "d1", "A1", 10, 2, key="ac-1"), 409, "idempotency_key_reuse")
    r1 = accept(api, "d2", "A1", 9, 2, key="ac-2")
    err(r1, 409, "not_exposed")
    w.scan("d2", {"libz": V}, 3)
    r2 = accept(api, "d2", "A1", 9, 2, key="ac-2")
    assert (r2.status_code, r2.json()) == (409, r1.json())
    r3 = accept(api, "d3", "A1", 9, 3, token=T1, key="ac-3")
    err(r3, 404, "not_found")
    r4 = accept(api, "d3", "A1", 9, 3, token=T1, key="ac-3")
    assert (r4.status_code, r4.json()) == (404, r3.json())
    assert api.exposures_all(deployment_id="d1")[0]["accepted_until"] == 9   # the repeat added nothing
    ok(api.release("libz", "1.3.0", 30))
    r5 = accept(api, "d1", "A1", 9, 2, key="ac-1")                            # stale day: repeat first
    assert (r5.status_code, r5.json()) == (201, j)


# ------------------------------------------------------------------ effects -----------------------------------
def test_accepted_until_overdue_and_weight(api):
    """"Every exposure record carries accepted_until: the highest until among the acceptances covering the day read,
    or null. On a day it is accepted, an exposure is not overdue and its weight (§11) is 0." It stays open (S9)."""
    w = _start(api)
    w.flag("A1", 2)
    w.other(12)                                   # d1 opened 2, fix_by 9: overdue
    assert api.summary() == {"day": 12, "open_exposures": 2, "overdue": 2, "exploited_open": 2,
                             "risk": 3 * 95 * 50 + 5 * 95 * 50}
    w.accept("d1", "A1", 14, 12)
    e = api.exposures_all()
    assert (e[0]["accepted_until"], e[0]["overdue"], e[0]["exploited"]) == (14, False, True)
    assert e[1]["accepted_until"] is None and e[1]["overdue"] is True
    assert api.summary() == {"day": 12, "open_exposures": 2, "overdue": 1, "exploited_open": 2, "risk": 5 * 95 * 50}
    w.accept("d1", "A1", 13, 12)                  # shorter: the highest until still counts
    w.other(13)
    w.accept("d1", "A1", 20, 13)
    assert api.exposures_all()[0]["accepted_until"] == 20
    w.other(15)
    w.accept("d3", "A1", 15, 15, token=T2)
    assert api.summary()["risk"] == 0
    w.other(16)
    e = api.exposures_all()
    assert (e[0]["accepted_until"], e[1]["accepted_until"], e[1]["overdue"]) == (20, None, True)
    w.other(21)
    assert api.exposures_all()[0]["accepted_until"] is None and api.exposures_all()[0]["overdue"] is True
    for a in (11, 12, 13, 14, 15, 20, 21):
        x = api.exposures_all(as_of=a)
        assert x == w.m.exposures(as_of=a), a
    assert [x["accepted_until"] for x in api.exposures_all(as_of=11)] == [None, None]
    assert [x["accepted_until"] for x in api.exposures_all(as_of=12)] == [14, None]
    assert [x["accepted_until"] for x in api.exposures_all(as_of=15)] == [20, 15]
    assert [x["accepted_until"] for x in api.exposures_all(token=T1, as_of=13)] == [20]
    assert [x["accepted_until"] for x in exposures_known(api, 13, 13, token=T1)] == [20]
    assert [x["accepted_until"] for x in exposures_known(api, 12, 12, token=T1)] == [14]
    w.all_reads()


def test_acceptance_attaches_to_the_pair(api):
    """Ruling S9: "accepted on a day when an acceptance of its deployment and advisory has from at most that day and
    until at least that day" — a later exposure of the same pair inside [from, until] is accepted too."""
    w = _start(api)
    w.accept("d1", "A1", 30, 3)
    w.scan("d1", {"libz": S}, 5)
    w.scan("d1", {"libz": V}, 8)
    e = api.exposures_all(deployment_id="d1")[0]
    assert (e["opened_day"], e["accepted_until"]) == (8, 30)
    w.other(31)
    assert api.exposures_all(deployment_id="d1")[0]["accepted_until"] is None
    w.all_reads()


def test_acceptance_and_severity_amendment(api):
    """Reading S18: an acceptance and an amendment of severity: weight 0 while accepted; after until, the amended
    severity and the moved fix_by count."""
    w = _start(api)
    w.accept("d1", "A1", 6, 4)
    w.amend("A1", 5, severity=20)
    w.other(7)
    e = api.exposures_all()[0]
    assert (e["fix_by"], e["overdue"], e["accepted_until"]) == (182, False, None)
    w.all_reads()


# ------------------------------------------------------------------ rule 4 -------------------------------------
def test_rule4_skips_only_accepted_on_the_plan_day(api):
    """"Rule 4 does not count an exposure accepted on the plan's day." An acceptance that ended the day before does
    not excuse: the plan must close it (d2 has every window)."""
    w = W(api)
    w.rel("libz", V, 0)
    w.rel("libz", S, 0)
    w.adv("A1", "libz", [R(None, S)], 95, 1)
    w.scan("d2", {"libz": V}, 2)
    w.accept("d2", "A1", 4, 2)
    up = [{"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": S}]
    p = ok(api.plan(4, 5), 201)["plan"]
    assert p["upgrades"] in ([], up)                         # accepted on day 4: not owed, allowed
    p = ok(api.plan(5, 5), 201)["plan"]
    assert p["upgrades"] == up, "accepted until 4, the day-5 plan must close it"


def test_rule4_closes_the_unaccepted_exposure(api):
    """Rule 4: an exposure that is not accepted is still owed when another one of the same deployment is accepted."""
    w = W(api)
    w.rel("libz", V, 0)
    w.rel("libz", S, 0)
    w.rel("libq", V, 0)
    w.rel("libq", S, 0)
    w.adv("A1", "libz", [R(None, S)], 95, 1)
    w.adv("Q1", "libq", [R(None, S)], 10, 1)
    w.scan("d2", {"libz": V, "libq": V}, 2)
    w.accept("d2", "A1", 40, 2)
    p = ok(api.plan(3, 2), 201)["plan"]
    q = {"deployment_id": "d2", "ecosystem": "plain", "package": "libq", "version": S}
    z = {"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": S}
    assert q in p["upgrades"] and all(u in (q, z) for u in p["upgrades"]), p


def test_failed_upgrade_and_repeat(api):
    """"A team may fail to carry out an upgrade of a plan. The deployment then runs what it ran before, and the scanner
    reports a change only when there is one": the exposure stays (same opened_day), the next plan owes it again."""
    w = W(api)
    w.rel("libz", V, 0)
    w.rel("libz", S, 0)
    w.adv("A1", "libz", [R(None, S)], 95, 1)
    w.scan("d2", {"libz": V}, 2)
    up = [{"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": S}]
    assert ok(api.plan(3, 1), 201)["plan"]["upgrades"] == up
    w.m.other(3)
    w.scan("d2", {"libz": V}, 4)                 # unchanged
    assert api.exposures_all()[0]["opened_day"] == 2
    assert ok(api.plan(4, 1), 201)["plan"]["upgrades"] == up
    w.m.other(4)
    assert ok(api.plan(5, 1), 201)["plan"]["upgrades"] == up       # no scan at all: still running 1.0.0
    w.m.other(5)
    w.all_reads()
