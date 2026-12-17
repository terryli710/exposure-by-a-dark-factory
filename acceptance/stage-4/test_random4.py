"""Random histories with late scans, amendments, withdrawals, late flags, changes and acceptances, checked against the
replay oracle for every (as_of, known) pair; then export → reset → import gives the same reads (§13, reading S15)."""
import random

import pytest

from lib import OPS, T1, T2, err, ok
from lib4 import R, accept, amend, flag, withdraw
from model4 import W, exposures_known, summary_known

VERS = ["1.0.0", "1.1.0", "1.2.0", "2.0.0", "2.1.0"]
PKGS = ["libz", "libq", "libr"]
RANGES = [[R(None, "1.2.0")], [R("1.1.0", "2.1.0")], [R("2.0.0", None)], [R(None, None)],
          [R(None, "1.1.0"), R("2.0.0", "2.1.0")]]


def _history(api, seed, steps=70):
    rnd = random.Random(seed)
    w = W(api)
    for p in PKGS:
        for v in VERS:
            w.rel(p, v, 0)
    day = 0
    advs, withdrawn, flagged = [], set(), set()
    for i in range(steps):
        k = rnd.random()
        if k < 0.10:
            day += rnd.randint(1, 3)
            w.other(day)
        elif k < 0.20 and len(advs) < 8:
            a = "A%d" % len(advs)
            w.adv(a, rnd.choice(PKGS), rnd.choice(RANGES), rnd.choice([10, 45, 75, 95]), day)
            advs.append(a)
        elif k < 0.55:
            dep = rnd.choice(["d1", "d2", "d3"])
            d = max(0, day - rnd.randint(0, 6)) if rnd.random() < 0.6 else day
            runs = {p: rnd.choice(VERS) for p in rnd.sample(PKGS, rnd.randint(0, 3))}
            w.scan(dep, runs, d)
        elif k < 0.65 and advs:
            a = rnd.choice(advs)
            if a in withdrawn:
                err(amend(api, a, day, severity=50), 409, "withdrawn")
                continue
            kw = rnd.choice([{"severity": rnd.choice([5, 40, 70, 90])}, {"ranges": rnd.choice(RANGES)},
                             {"severity": 99, "ranges": rnd.choice(RANGES)}])
            w.amend(a, day, **kw)
        elif k < 0.69 and advs:
            a = rnd.choice(advs)
            if a in withdrawn:
                err(withdraw(api, a, day), 409, "withdrawn")
                continue
            w.withdraw(a, day)
            withdrawn.add(a)
        elif k < 0.75 and advs:
            a = rnd.choice(advs)
            if a in withdrawn or a in flagged:
                continue
            pub = next(e[0] for e in w.m.log if e[2] == "advisory" and e[3]["aid"] == a)
            w.flag(a, day, since=rnd.randint(pub, day) if rnd.random() < 0.7 else None)
            flagged.add(a)
        elif k < 0.80:
            w.change(rnd.choice(["d1", "d2", "d3"]), day, criticality=rnd.randint(1, 5))
        else:
            dep = rnd.choice(["d1", "d2", "d3"])
            a = rnd.choice(advs) if advs else "NOPE"
            until = day + rnd.randint(0, 6)
            tok = rnd.choice([OPS, T1 if dep != "d3" else T2])
            if w.m.open_now(dep, a):
                w.accept(dep, a, until, day, token=tok)
            else:
                err(accept(api, dep, a, until, day, token=tok), 409, "not_exposed")
    return w


@pytest.mark.parametrize("seed", [401, 402, 403, 404])
def test_random_history_all_reads(raw_api, seed):
    w = _history(raw_api, seed)
    for a in w.m.adv_pk:
        assert ok(raw_api.get("/advisories/" + a, OPS))["advisory"] == w.m.advisory_record(a), a
    w.all_reads()
    assert raw_api.exposures_all(token=T1) == w.m.exposures(team="t1")


@pytest.mark.parametrize("seed", [411])
def test_random_history_export_import(raw_api, seed):
    """§13 "After an import, the service behaves as the exporting one would have": every (as_of, known) read, a key
    replay and a second export equal (the order of acceptance must travel)."""
    api = raw_api
    w = _history(api, seed, steps=50)
    r = api.scan("d1", {"libz": "1.0.0"}, w.m.high, key="exp-1")
    j = ok(r, 200)
    w.m.scan("d1", {"libz": "1.0.0"}, w.m.high)
    doc = api.get("/_test/export")
    assert doc.status_code == 200
    h = w.m.high
    reads = {(a, k): (exposures_known(api, a, k), summary_known(api, a, k)) for a in range(h + 1)
             for k in range(a, h + 1)}
    api.reset(w.w)
    assert api.summary()["day"] == 0
    r = api.post("/_test/import", None, raw=doc.content, key=None)
    assert r.status_code == 204, r.text
    for (a, k), v in reads.items():
        assert (exposures_known(api, a, k), summary_known(api, a, k)) == v, (a, k)
    r2 = api.scan("d1", {"libz": "1.0.0"}, w.m.high, key="exp-1")
    assert (r2.status_code, r2.json()) == (200, j)
    w.all_reads()
    doc2 = api.get("/_test/export")
    api.reset(w.w)
    assert api.post("/_test/import", None, raw=doc2.content, key=None).status_code == 204
    w.all_reads()
    # later behaviour: a late scan inside the window and a new acceptance work against the imported state
    w.scan("d2", {"libz": "1.0.0"}, max(0, h - 3))
    w.all_reads()


def test_reset_clears_stage4_state(api):
    """§4 reset "replaces all state": amendments, withdrawals, acceptances and late scans are gone; the highest day is
    0 and an advisory id can be published again."""
    w = _history(api, 421, steps=40)
    api.reset(w.w)
    assert api.summary() == {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    ok(api.release("libz", "1.0.0", 0))
    j = ok(api.advisory("A0", "libz", [R(None, None)], 50, 0))["advisory"]
    assert j["amended_day"] is None and j["withdrawn_day"] is None and j["exploited_day"] is None
    ok(api.scan("d1", {"libz": "1.0.0"}, 0))
    assert api.exposures_all()[0]["accepted_until"] is None
