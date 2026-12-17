"""Stage 4 "Reading what was known" (rulings S4, S11, S14)."""
import pytest

from lib import FEED, OPS, T1, T2, err, ok
from lib4 import R
from model4 import W, exposures_known, summary_known

V, S = "1.0.0", "1.2.0"


def _start(api):
    w = W(api)
    w.rel("libz", V, 0)
    w.rel("libz", S, 0)
    w.adv("A1", "libz", [R(None, S)], 75, 1)
    return w


@pytest.mark.parametrize("path", ["/exposures", "/summary"])
@pytest.mark.parametrize("q", [{"as_of": "4", "known": "3"}, {"as_of": "4", "known": "11"}, {"known": "5"},
                               {"as_of": "4", "known": "abc"}, {"as_of": "4", "known": ""},
                               {"as_of": "4", "known": "5.0"}, {"as_of": "4", "known": "+5"},
                               {"as_of": "4", "known": "05"}, {"as_of": "4", "known": " 5"},
                               {"as_of": "4", "known": "-1"}, {"as_of": "11", "known": "11"},
                               {"as_of": "x", "known": "5"}, {"as_of": "-1", "known": "5"}])
def test_bad_known_is_422(api, path, q):
    """"known together with as_of: a day from as_of up to the highest accepted day. Anything else, or known without
    as_of, is 422 validation_failed, checked after as_of." (Highest day 10.)"""
    ok(api.release("libz", V, 10))
    err(api.get(path, OPS, params=q), 422, "validation_failed")


@pytest.mark.parametrize("path", ["/exposures", "/summary"])
def test_repeated_known_is_422(api, path):
    """R10/P4: a repeated query parameter is not a day."""
    ok(api.release("libz", V, 10))
    err(api.call("GET", path + "?as_of=4&known=5&known=5", OPS), 422, "validation_failed")


def test_known_limits_and_order(api):
    """known = as_of and known = highest are accepted; limit/after errors come before as_of/known (P4)."""
    ok(api.release("libz", V, 10))
    for q in ({"as_of": 4, "known": 4}, {"as_of": 4, "known": 10}, {"as_of": 10, "known": 10}, {"as_of": 0, "known": 0}):
        ok(api.get("/exposures", OPS, params=q), 200)
        ok(api.get("/summary", OPS, params=q), 200)
    err(api.get("/exposures", OPS, params={"limit": 0, "as_of": 4, "known": 3}), 422, "validation_failed")


def test_known_callers(api):
    """§5 and P5 continue: /summary is ops only, also with known; a team reads its own exposures with known."""
    w = _start(api)
    w.scan("d1", {"libz": V}, 3)
    w.scan("d3", {"libz": V}, 3)
    err(api.get("/summary", T1, params={"as_of": 3, "known": 3}), 403, "forbidden")
    j = ok(api.get("/exposures", T1, params={"as_of": 3, "known": 3}))
    assert [x["deployment_id"] for x in j["exposures"]] == ["d1"]
    err(api.get("/exposures", T1, params={"as_of": 3, "known": 3, "deployment_id": "d3"}), 404, "not_found")
    err(api.get("/exposures", FEED, params={"as_of": 3, "known": 3}), 403, "forbidden")
    assert [x["deployment_id"] for x in exposures_known(api, 3, 3, token=T2)] == ["d3"]


def test_knowledge_set_by_hand(api):
    """Reading S9: "as if the only requests made were those it accepted before it first accepted a request with a day
    greater than known". Requests: scan of day 5, a request of day 9, a late scan of day 6 accepted after it."""
    w = _start(api)
    w.scan("d1", {"libz": S}, 5)
    w.other(9)
    w.scan("d1", {"libz": V}, 6)
    assert exposures_known(api, 6, 6) == []                         # the late scan came after the day-9 request
    assert exposures_known(api, 6, 8) == []
    assert [x["opened_day"] for x in exposures_known(api, 6, 9)] == [6]
    assert [x["opened_day"] for x in api.exposures_all(as_of=6)] == [6]
    assert summary_known(api, 6, 6) == {"day": 6, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    assert summary_known(api, 7, 9)["open_exposures"] == 1
    w.all_reads()


def test_refusals_and_repeats_do_not_cut(api):
    """Ruling S4: only accepted requests count. A refused request with a higher day (409 already_released, 409
    unknown_release) and a repeat do not end what is known; the late scan after them is inside known = highest."""
    w = _start(api)
    w.scan("d1", {"libz": S}, 2, )
    w.other(10)
    err(api.release("libz", V, 12), 409, "already_released")
    err(api.scan("d2", {"libz": "7.7.7"}, 12), 409, "unknown_release")
    w.scan("d1", {"libz": V}, 4)
    assert summary_known(api, 4, 10)["open_exposures"] == 1
    assert summary_known(api, 4, 9)["open_exposures"] == 0
    ok(api.release("libz", "1.3.0", 10, key="same-1"))
    w.m.release("libz", "1.3.0", 10)
    ok(api.release("libz", "1.3.0", 10, key="same-1"))       # repeat: nothing new
    w.all_reads()


def test_known_mixed_history(api):
    """Every (as_of, known) pair against the oracle with late scans, amendments, a withdrawal, a late flag, a change
    and acceptances, each accepted after requests of later days."""
    w = _start(api)
    w.adv("A2", "libz", [R(None, None)], 40, 1)
    w.scan("d1", {"libz": V}, 2)
    w.scan("d2", {"libz": S}, 2)
    w.other(5)
    w.scan("d2", {"libz": V}, 3)
    w.amend("A1", 6, severity=95)
    w.accept("d2", "A2", 9, 6)
    w.scan("d3", {"libz": V}, 4)
    w.change("d1", 7, criticality=5)
    w.flag("A2", 8, since=2)
    w.scan("d1", {"libz": S}, 6)
    w.withdraw("A1", 9)
    w.scan("d3", {"libz": S}, 8)
    w.other(11)
    w.accept("d1", "A2", 20, 11, token=T1)
    w.amend("A2", 12, ranges=[R("1.1.0", None)])
    w.scan("d1", {"libz": V}, 10)
    w.all_reads()


def test_known_pages(api):
    """"Every other query parameter of GET /exposures applies as without as_of" — also with known: limit/after pages
    and the deployment_id filter."""
    w = _start(api)
    w.adv("A2", "libz", [R(None, None)], 40, 1)
    w.adv("A3", "libz", [R(None, None)], 40, 1)
    for d in ("d1", "d2", "d3"):
        w.scan(d, {"libz": V}, 2)
    w.other(6)
    w.scan("d2", {"libz": S}, 3)
    full = exposures_known(api, 4, 6)
    assert full == w.m.exposures(as_of=4, known=6)
    got, after = [], None
    while True:
        p = {"as_of": 4, "known": 6, "limit": 2}
        if after:
            p["after"] = after
        j = ok(api.get("/exposures", OPS, params=p))
        got += j["exposures"]
        if not j["has_more"]:
            break
        after = j["exposures"][-1]["deployment_id"] + "/" + j["exposures"][-1]["advisory_id"]
    assert got == full
    assert exposures_known(api, 4, 5, deployment_id="d2") == w.m.exposures(as_of=4, known=5, deployment_id="d2")
    assert len(exposures_known(api, 4, 5, deployment_id="d2")) == 3


def test_known_does_not_change_state(api):
    """A read changes nothing: the highest day stays, and the same reads answer the same."""
    w = _start(api)
    w.scan("d1", {"libz": V}, 2)
    w.other(5)
    a = (exposures_known(api, 3, 4), summary_known(api, 3, 4), api.summary())
    assert (exposures_known(api, 3, 4), summary_known(api, 3, 4), api.summary()) == a
    ok(api.release("libz", "1.4.0", 5))
