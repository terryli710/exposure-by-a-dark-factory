"""Stage 4 "Amendments and withdrawals" and the advisory record."""
import pytest

from lib import FEED, OPS, SCAN, T1, err, ok
from lib4 import ALL, R, adv_get, amend, flag, withdraw
from model4 import Model4, compare4
from lib import world


def _base(api):
    ok(api.release("libz", "1.0.0", 1))
    ok(api.release("libz", "1.5.0", 1))
    ok(api.advisory("A1", "libz", [R("1.0.0", "1.2.0")], 75, 2, lik=120))
    ok(api.scan("d1", {"libz": "1.0.0"}, 3))


# ------------------------------------------------------------------ callers, path, body -------------------------
@pytest.mark.parametrize("path", ["amendments", "withdrawal"])
def test_only_feed(api, path):
    """"POST /advisories/{advisory_id}/amendments  feed" / "POST /advisories/{advisory_id}/withdrawal  feed";
    §5 401 / 403."""
    _base(api)
    body = {"day": 5, "severity": 80} if path == "amendments" else {"day": 5}
    for tok in (OPS, SCAN, T1):
        err(api.post("/advisories/A1/" + path, tok, body), 403, "forbidden")
    err(api.post("/advisories/A1/" + path, None, body), 401, "unauthenticated")
    err(api.post("/advisories/A1/" + path, "nope-tok", body), 401, "unauthenticated")
    assert adv_get(api, "A1")["amended_day"] is None and adv_get(api, "A1")["withdrawn_day"] is None


@pytest.mark.parametrize("path", ["amendments", "withdrawal"])
def test_unknown_advisory_404_before_body(api, path):
    """§4 "An unknown id in a path is 404 not_found"; order: the ids in the path before the body."""
    err(api.post("/advisories/NOPE/" + path, FEED, {"day": 1, "severity": 50}), 404, "not_found")
    err(api.post("/advisories/NOPE/" + path, FEED, {}), 404, "not_found")
    err(api.post("/advisories/NOPE/" + path, FEED, raw=b"{"), 404, "not_found")


BAD_AMEND = {
    "day-only": {"day": 5},
    "no-day": {"severity": 50},
    "day-str": {"day": "5", "severity": 50},
    "day-float": {"day": 5.5, "severity": 50},
    "day-neg": {"day": -1, "severity": 50},
    "day-bool": {"day": True, "severity": 50},
    "day-null": {"day": None, "severity": 50},
    "sev-101": {"day": 5, "severity": 101},
    "sev-neg": {"day": 5, "severity": -1},
    "sev-float": {"day": 5, "severity": 75.5},
    "sev-str": {"day": 5, "severity": "75"},
    "sev-bool": {"day": 5, "severity": True},
    "sev-null": {"day": 5, "severity": None},
    "ranges-empty": {"day": 5, "ranges": []},
    "ranges-11": {"day": 5, "ranges": [R("1.0.%d" % i, "1.0.%d" % (i + 1)) for i in range(11)]},
    "ranges-badver": {"day": 5, "ranges": [R("1.0", "2.0.0")]},
    "ranges-equal": {"day": 5, "ranges": [R("2.0.0", "2.0.0")]},
    "ranges-reversed": {"day": 5, "ranges": [R("2.0.0", "1.0.0")]},
    "ranges-missing-key": {"day": 5, "ranges": [{"introduced": "1.0.0"}]},
    "ranges-extra-key": {"day": 5, "ranges": [{"introduced": None, "fixed": None, "x": 1}]},
    "ranges-not-list": {"day": 5, "ranges": {"introduced": None, "fixed": None}},
    "ranges-null": {"day": 5, "ranges": None},
    "extra-likelihood": {"day": 5, "severity": 50, "likelihood": 10},
    "extra-package": {"day": 5, "severity": 50, "package": "libz"},
    "extra-ecosystem": {"day": 5, "severity": 50, "ecosystem": "plain"},
    "extra-advisory_id": {"day": 5, "severity": 50, "advisory_id": "A1"},
    "not-object": [5],
}


@pytest.mark.parametrize("name", sorted(BAD_AMEND))
def test_bad_amendment_is_422(api, name):
    """"An amendment carries day and at least one of ranges and severity, each as in §7." §4 malformed body, missing
    field, wrong type, value out of range, unnamed field → 422 validation_failed, changing nothing."""
    _base(api)
    err(api.post("/advisories/A1/amendments", FEED, BAD_AMEND[name]), 422, "validation_failed")
    a = adv_get(api, "A1")
    assert a["amended_day"] is None and a["severity"] == 75 and a["ranges"] == [R("1.0.0", "1.2.0")]


def test_amendment_bounds_of_another_ecosystem_grammar_is_422(api):
    """"each as in §7": a range bound must be a version of the advisory's ecosystem (§3 for plain)."""
    _base(api)
    err(amend(api, "A1", 5, ranges=[R("1.0.0.0.0.0", None)]), 422, "validation_failed")
    err(amend(api, "A1", 5, ranges=[R("v1", None)]), 422, "validation_failed")


@pytest.mark.parametrize("name", ["extra-sev", "extra-ranges", "no-day", "day-str", "day-neg", "not-object"])
def test_bad_withdrawal_is_422(api, name):
    """"A withdrawal carries day only." §4 → 422 validation_failed, changing nothing."""
    body = {"extra-sev": {"day": 5, "severity": 1}, "extra-ranges": {"day": 5, "ranges": ALL}, "no-day": {},
            "day-str": {"day": "5"}, "day-neg": {"day": -1}, "not-object": [5]}[name]
    _base(api)
    err(api.post("/advisories/A1/withdrawal", FEED, body), 422, "validation_failed")
    assert adv_get(api, "A1")["withdrawn_day"] is None
    assert len(api.exposures_all()) == 1


@pytest.mark.parametrize("path", ["amendments", "withdrawal"])
@pytest.mark.parametrize("key", [None, "", "x" * 201])
def test_key_required(api, path, key):
    """"Both take an Idempotency-Key as in §12": a missing or invalid one is 422 validation_failed."""
    _base(api)
    body = {"day": 5, "severity": 80} if path == "amendments" else {"day": 5}
    err(api.post("/advisories/A1/" + path, FEED, body, key=key), 422, "validation_failed")
    a = adv_get(api, "A1")
    assert a["amended_day"] is None and a["withdrawn_day"] is None


# ------------------------------------------------------------------ answers and record -------------------------
def test_record_shape_new_and_flagged(api):
    """"The advisory record ... always carries amended_day (the day of its last amendment, or null) and withdrawn_day
    (or null)" — in the 201 of a publication, the 200 of a flag and GET."""
    ok(api.release("libz", "1.0.0", 1))
    j = ok(api.advisory("A1", "libz", [R("1.0.0", "1.2.0")], 75, 2, lik=120), 201)["advisory"]
    assert j["amended_day"] is None and j["withdrawn_day"] is None
    j = ok(flag(api, "A1", 4), 200)["advisory"]
    assert j["exploited_day"] == 4 and j["amended_day"] is None and j["withdrawn_day"] is None
    assert adv_get(api, "A1") == j


def test_amendment_answer_and_record(api):
    """"From then on, the advisory has the new values." "The advisory record shows its current ranges and severity"
    and amended_day: the day of its last amendment. Only ranges keeps severity; only severity keeps ranges; ranges
    replace the list."""
    _base(api)
    j = ok(amend(api, "A1", 5, ranges=[R("1.0.0", "1.3.0"), R("2.0.0", None)]), 200)
    assert j == {"advisory": {"advisory_id": "A1", "ecosystem": "plain", "package": "libz",
                              "ranges": [R("1.0.0", "1.3.0"), R("2.0.0", None)], "severity": 75, "likelihood": 120,
                              "published_day": 2, "exploited_day": None, "amended_day": 5, "withdrawn_day": None}}
    assert adv_get(api, "A1") == j["advisory"]
    j = ok(amend(api, "A1", 7, severity=0), 200)["advisory"]
    assert j["severity"] == 0 and j["ranges"] == [R("1.0.0", "1.3.0"), R("2.0.0", None)] and j["amended_day"] == 7
    j = ok(amend(api, "A1", 7, severity=100, ranges=[R(None, "1.1.0")]), 200)["advisory"]
    assert j["severity"] == 100 and j["ranges"] == [R(None, "1.1.0")] and j["amended_day"] == 7
    j = ok(amend(api, "A1", 9, severity=100), 200)["advisory"]   # same values: still an amendment
    assert j["amended_day"] == 9
    assert adv_get(api, "A1") == j


def test_withdrawal_answer_and_record(api):
    """"A withdrawal carries day only. From then on, the advisory exposes nothing." The record still shows its current
    ranges and severity and withdrawn_day."""
    _base(api)
    ok(amend(api, "A1", 4, severity=30))
    j = ok(withdraw(api, "A1", 6), 200)["advisory"]
    assert j == {"advisory_id": "A1", "ecosystem": "plain", "package": "libz", "ranges": [R("1.0.0", "1.2.0")],
                 "severity": 30, "likelihood": 120, "published_day": 2, "exploited_day": None, "amended_day": 4,
                 "withdrawn_day": 6}
    assert adv_get(api, "A1") == j


def test_withdrawn_refusals(api):
    """"Amending, withdrawing or flagging (§7) a withdrawn advisory is 409 withdrawn." It changes nothing; the id
    stays taken (§7 409 already_exists)."""
    _base(api)
    ok(withdraw(api, "A1", 6))
    before = adv_get(api, "A1")
    err(amend(api, "A1", 7, severity=10), 409, "withdrawn")
    err(amend(api, "A1", 7, ranges=ALL), 409, "withdrawn")
    err(withdraw(api, "A1", 7), 409, "withdrawn")
    err(flag(api, "A1", 7), 409, "withdrawn")
    err(flag(api, "A1", 7, since=3), 409, "withdrawn")
    err(api.advisory("A1", "libz", ALL, 50, 7), 409, "already_exists")
    assert adv_get(api, "A1") == before
    assert api.exposures_all() == []
    # the refusals did not raise the highest day: a request of day 6 is still accepted
    ok(api.release("libz", "1.6.0", 6))


def test_amend_and_withdraw_stale_time(api):
    """§3: "Every other request keeps §3's rule": an amendment or withdrawal 1 lower than the highest day is 409
    stale_time, changing nothing."""
    _base(api)
    ok(api.release("libz", "1.6.0", 10))
    err(amend(api, "A1", 9, severity=10), 409, "stale_time")
    err(withdraw(api, "A1", 9), 409, "stale_time")
    a = adv_get(api, "A1")
    assert a["amended_day"] is None and a["withdrawn_day"] is None and a["severity"] == 75
    ok(amend(api, "A1", 10, severity=10))
    ok(withdraw(api, "A1", 10))


def test_idempotency_amend_withdraw(api):
    """"Both take an Idempotency-Key as in §12": the same key and body return the first answer and change nothing,
    also after later amendments; another body or path is 409 idempotency_key_reuse; a remembered refusal repeats."""
    _base(api)
    r1 = amend(api, "A1", 5, severity=95, key="am-1")
    j1 = ok(r1, 200)
    ok(amend(api, "A1", 6, severity=20))
    r2 = amend(api, "A1", 5, severity=95, key="am-1")
    assert (r2.status_code, r2.json()) == (200, j1)
    assert adv_get(api, "A1")["severity"] == 20 and adv_get(api, "A1")["amended_day"] == 6
    err(amend(api, "A1", 5, severity=96, key="am-1"), 409, "idempotency_key_reuse")
    err(withdraw(api, "A1", 5, key="am-1"), 409, "idempotency_key_reuse")
    jw = ok(withdraw(api, "A1", 7, key="wd-1"), 200)
    r3 = withdraw(api, "A1", 7, key="wd-1")
    assert (r3.status_code, r3.json()) == (200, jw)
    rr = amend(api, "A1", 8, severity=10, key="am-2")
    err(rr, 409, "withdrawn")
    r4 = amend(api, "A1", 8, severity=10, key="am-2")
    assert (r4.status_code, r4.json()) == (409, rr.json())
    ok(api.release("libz", "1.7.0", 20))
    r5 = amend(api, "A1", 5, severity=95, key="am-1")     # its day is stale now: the repeat comes first
    assert (r5.status_code, r5.json()) == (200, j1)


# ------------------------------------------------------------------ effects on exposures ------------------------
def test_amended_ranges_close_and_reopen(raw_api):
    """"An advisory has, at a moment, the ranges ... of its last amendment up to that moment"; an exposure that closes
    and later holds again is a new one (§9) with opened_day the day of its first moment. as_of shows each day."""
    api = raw_api
    w = world()
    api.reset(w)
    m = Model4(w)

    def do(fn, mfn):
        ok(fn())
        mfn()
    do(lambda: api.release("libz", "1.0.0", 1), lambda: m.release("libz", "1.0.0", 1))
    do(lambda: api.release("libz", "2.0.0", 1), lambda: m.release("libz", "2.0.0", 1))
    do(lambda: api.advisory("A1", "libz", [R(None, "1.5.0")], 75, 2), lambda: m.advisory("A1", "libz", [R(None, "1.5.0")], 75, 2))
    do(lambda: api.scan("d1", {"libz": "1.0.0"}, 3), lambda: m.scan("d1", {"libz": "1.0.0"}, 3))
    do(lambda: api.scan("d2", {"libz": "2.0.0"}, 3), lambda: m.scan("d2", {"libz": "2.0.0"}, 3))
    do(lambda: amend(api, "A1", 5, ranges=[R("1.1.0", None)]), lambda: m.amend("A1", 5, ranges=[R("1.1.0", None)]))
    # d1 (1.0.0) is no longer inside; d2 (2.0.0) now is, opened on day 5
    do(lambda: amend(api, "A1", 8, ranges=[R(None, None)]), lambda: m.amend("A1", 8, ranges=[R(None, None)]))
    ex = api.exposures_all()
    assert [(e["deployment_id"], e["opened_day"]) for e in ex] == [("d1", 8), ("d2", 5)]
    for d in range(0, 9):
        compare4(api, m, as_of=d)
    compare4(api, m)


def test_amended_severity_moves_fix_by(api):
    """Rule 5 "an exposure's fix_by is its opened_day plus the days §9 gives for the advisory's severity on the day
    read: the highest accepted day, or as_of" (auditor S5)."""
    ok(api.release("libz", "1.0.0", 1))
    ok(api.advisory("A1", "libz", ALL, 95, 2))
    ok(api.scan("d1", {"libz": "1.0.0"}, 3))                  # opened 3, fix_by 10
    ok(api.release("libz", "1.0.1", 11))
    e = api.exposures_all()[0]
    assert (e["fix_by"], e["overdue"]) == (10, True)
    assert api.summary()["risk"] == 3 * 95 * 5
    ok(amend(api, "A1", 12, severity=20))
    e = api.exposures_all()[0]
    assert (e["opened_day"], e["fix_by"], e["overdue"]) == (3, 183, False)
    assert api.summary() == {"day": 12, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 3 * 20}
    e11 = api.exposures_all(as_of=11)[0]
    assert (e11["fix_by"], e11["overdue"]) == (10, True)
    assert api.summary(as_of=11)["risk"] == 3 * 95 * 5
    ok(amend(api, "A1", 14, severity=70))
    e = api.exposures_all()[0]
    assert (e["fix_by"], e["overdue"]) == (33, False)
    assert api.exposures_all(as_of=12)[0]["fix_by"] == 183
    assert api.exposures_all(as_of=13)[0]["fix_by"] == 183
    ok(amend(api, "A1", 14, severity=40))                       # same day: the last amendment counts
    assert api.exposures_all()[0]["fix_by"] == 93
    assert api.exposures_all(as_of=14)[0]["fix_by"] == 93


def test_withdrawal_exposes_nothing(raw_api):
    """"A withdrawal carries day only. From then on, the advisory exposes nothing." "It covers nothing ... after its
    withdrawal." as_of before the withdrawal still shows the exposures; a plan has nothing to close."""
    api = raw_api
    w = world()
    api.reset(w)
    m = Model4(w)
    for f, g in [(lambda: api.release("libz", "1.0.0", 1), lambda: m.release("libz", "1.0.0", 1)),
                 (lambda: api.release("libz", "1.2.0", 1), lambda: m.release("libz", "1.2.0", 1)),
                 (lambda: api.advisory("A1", "libz", [R(None, "1.2.0")], 95, 2), lambda: m.advisory("A1", "libz", [R(None, "1.2.0")], 95, 2)),
                 (lambda: api.advisory("A2", "libz", [R(None, "1.2.0")], 50, 2), lambda: m.advisory("A2", "libz", [R(None, "1.2.0")], 50, 2)),
                 (lambda: api.scan("d2", {"libz": "1.0.0"}, 3), lambda: m.scan("d2", {"libz": "1.0.0"}, 3)),
                 (lambda: flag(api, "A1", 4), lambda: m.exploited("A1", 4)),
                 (lambda: withdraw(api, "A1", 6), lambda: m.withdraw("A1", 6)),
                 (lambda: withdraw(api, "A2", 6), lambda: m.withdraw("A2", 6))]:
        ok(f())
        g()
    assert api.exposures_all() == []
    assert api.summary() == {"day": 6, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    for d in range(0, 7):
        compare4(api, m, as_of=d)
    assert len(api.exposures_all(as_of=5)) == 2
    p = ok(api.plan(7, 5), 201)["plan"]          # d2 has windows every day; nothing to close
    assert p["upgrades"] in ([], [{"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": "1.2.0"}])
    # a later scan of a vulnerable version opens nothing for a withdrawn advisory
    ok(api.scan("d1", {"libz": "1.0.0"}, 8))
    assert api.exposures_all() == []


def test_plan_uses_amended_ranges(api):
    """Plans follow the advisory "at a moment" (§10 "An upgrade closes an exposure when the advisory's ranges do not
    contain the upgrade's version"): an amendment that gives a fix makes rule 4 owe the upgrade."""
    ok(api.release("libz", "1.0.0", 1))
    ok(api.release("libz", "1.2.0", 1))
    ok(api.advisory("A1", "libz", ALL, 80, 2))
    ok(api.scan("d2", {"libz": "1.0.0"}, 3))
    assert ok(api.plan(3, 1), 201)["plan"]["upgrades"] == []     # nothing closes it yet
    ok(amend(api, "A1", 4, ranges=[R(None, "1.2.0")]))
    p = ok(api.plan(4, 1), 201)["plan"]
    assert p["upgrades"] == [{"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": "1.2.0"}]
    ok(amend(api, "A1", 5, ranges=[R(None, "1.3.0")]))              # 1.2.0 no longer closes; 1.3.0 not released
    assert ok(api.plan(5, 1), 201)["plan"]["upgrades"] in ([], p["upgrades"])
