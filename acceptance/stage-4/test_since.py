"""Stage 4 "Exploits found late": `since` on POST /advisories/{id}/exploited."""
import pytest

from lib import FEED, err, ok
from lib4 import ALL, adv_get, flag
from model4 import exposures_known, summary_known


def _base(api):
    ok(api.release("libz", "1.0.0", 1))
    ok(api.advisory("A1", "libz", ALL, 50, 5))
    ok(api.scan("d1", {"libz": "1.0.0"}, 6))
    ok(api.release("libz", "1.0.1", 20))


@pytest.mark.parametrize("since", [21, -1, 9.5, 9.0, True, "9", None, [9]])
def test_bad_since_is_422(api, since):
    """"since: the day from which the advisory has been exploited, an integer from 0 to the flag's day. Anything else
    is 422 validation_failed." Changes nothing."""
    _base(api)
    err(api.post("/advisories/A1/exploited", FEED, {"day": 20, "since": since}), 422, "validation_failed")
    assert adv_get(api, "A1")["exploited_day"] is None


def test_since_limits(api):
    """since = the flag's day and since = published_day are accepted; since < published_day is 409
    before_publication; "The advisory's exploited_day becomes since"."""
    _base(api)
    ok(api.advisory("A2", "libz", ALL, 50, 20))
    err(flag(api, "A1", 20, since=4), 409, "before_publication")
    err(flag(api, "A1", 20, since=0), 409, "before_publication")
    assert adv_get(api, "A1")["exploited_day"] is None
    j = ok(flag(api, "A1", 20, since=5), 200)["advisory"]
    assert j["exploited_day"] == 5 and j["published_day"] == 5
    assert adv_get(api, "A1") == j
    j = ok(flag(api, "A2", 20, since=20), 200)["advisory"]
    assert j["exploited_day"] == 20
    err(flag(api, "A2", 20, since=20), 409, "already_exploited")


def test_since_zero_on_day_zero_advisory(api):
    """"an integer from 0 to the flag's day": since 0 for an advisory published on day 0."""
    ok(api.advisory("A0", "libz", ALL, 50, 0))
    assert ok(flag(api, "A0", 3, since=0), 200)["advisory"]["exploited_day"] == 0


def test_without_since_is_the_flag_day(api):
    """"without it, the flag's day, as in §7"."""
    _base(api)
    assert ok(flag(api, "A1", 20), 200)["advisory"]["exploited_day"] == 20


def test_flag_check_order(api):
    """Ruling S13 (corrected): 404 unknown advisory (path) before the body; body 422 (since out of range) before the key
    and stale_time; stale_time before the state refusal before_publication."""
    _base(api)
    err(flag(api, "NOPE", 20, since=99), 404, "not_found")
    err(flag(api, "NOPE", 3), 404, "not_found")
    err(flag(api, "A1", 3, since=4), 422, "validation_failed")       # since > day, and day stale
    err(flag(api, "A1", 19, since=2), 409, "stale_time")              # stale before before_publication
    err(api.post("/advisories/A1/exploited", FEED, {"day": 20, "since": 9}, key=None), 422, "validation_failed")
    assert adv_get(api, "A1")["exploited_day"] is None


def test_since_shows_exploited_now_and_weight(api):
    """"The advisory's exploited_day becomes since": with the flag accepted, every read from since on shows the exposure
    exploited (×10); as_of before since does not (Reading the past)."""
    _base(api)
    ok(flag(api, "A1", 20, since=9))
    e = api.exposures_all()[0]
    assert e["exploited"] is True
    assert api.summary()["risk"] == 3 * 50 * 10 and api.summary()["exploited_open"] == 1
    assert api.exposures_all(as_of=20)[0]["exploited"] is True
    assert api.exposures_all(as_of=8)[0]["exploited"] is False
    assert api.summary(as_of=8)["risk"] == 3 * 50


def test_known_before_the_flag_shows_not_exploited(api):
    """"Reading what was known": with known below the day the flag was accepted, the flag is not among the requests
    made, so the advisory is not exploited in that answer. Ruling S14: without known (or once the flag is known),
    a day from since on shows exploited ("Reading the past shows each day as it is known now")."""
    _base(api)
    ok(api.release("libz", "1.0.2", 22))
    ok(flag(api, "A1", 24, since=9))
    assert exposures_known(api, 22, 22)[0]["exploited"] is False
    assert summary_known(api, 22, 22)["exploited_open"] == 0
    assert exposures_known(api, 24, 24)[0]["exploited"] is True
    # ruling S14: as_of between since and the flag's day, without known (or with known >= the flag's day): exploited
    assert exposures_known(api, 22, 24)[0]["exploited"] is True
    assert summary_known(api, 22, 24)["risk"] == 3 * 50 * 10
    assert api.exposures_all(as_of=22)[0]["exploited"] is True
    assert api.exposures_all(as_of=9)[0]["exploited"] is True
    assert api.summary(as_of=9) == {"day": 9, "open_exposures": 1, "overdue": 0, "exploited_open": 1,
                                    "risk": 3 * 50 * 10}
    assert api.exposures_all(as_of=8)[0]["exploited"] is False


def test_since_idempotent(api):
    """The flag keeps §12: same key and body repeat the answer, also a remembered before_publication; another since
    with the same key is 409 idempotency_key_reuse."""
    _base(api)
    r1 = flag(api, "A1", 20, since=3, key="fl-1")
    err(r1, 409, "before_publication")
    r2 = flag(api, "A1", 20, since=3, key="fl-1")
    assert (r2.status_code, r2.json()) == (409, r1.json())
    err(flag(api, "A1", 20, since=7, key="fl-1"), 409, "idempotency_key_reuse")
    j = ok(flag(api, "A1", 20, since=7, key="fl-2"))
    r3 = flag(api, "A1", 20, since=7, key="fl-2")
    assert (r3.status_code, r3.json()) == (200, j)
