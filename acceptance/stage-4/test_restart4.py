"""§2 state survives SIGKILL, with the stage-4 writes (reading S14): amendments, withdrawals, flags with since,
acceptances and late scans, their order of acceptance (which `known` needs) and their remembered answers."""
from lib import OPS, T1, Api, err, hard_restart, ok
from lib4 import R, accept, amend, flag, withdraw
from model4 import W, exposures_known


def test_kill_keeps_stage4_writes(api):
    w = W(api)
    w.rel("libz", "1.0.0", 0)
    w.rel("libz", "1.2.0", 0)
    w.adv("A1", "libz", [R(None, "1.2.0")], 95, 1)
    w.adv("A2", "libz", [R(None, None)], 40, 1)
    w.scan("d1", {"libz": "1.0.0"}, 2)
    w.scan("d2", {"libz": "1.2.0"}, 2)
    w.other(8)
    kept = {}
    kept["late"] = (lambda k: api.scan("d2", {"libz": "1.0.0"}, 4, key=k))
    kept["amend"] = (lambda k: amend(api, "A1", 8, severity=20, key=k))
    kept["flag"] = (lambda k: flag(api, "A2", 8, since=3, key=k))
    kept["accept"] = (lambda k: accept(api, "d1", "A2", 30, 8, token=T1, key=k))
    kept["refused"] = (lambda k: accept(api, "d2", "NOPE", 30, 8, key=k))
    first = {}
    for name, fn in kept.items():
        first[name] = fn("rk-" + name)
    w.m.scan("d2", {"libz": "1.0.0"}, 4)
    w.m.amend("A1", 8, severity=20)
    w.m.exploited("A2", 8, 3)
    w.m.accept("d1", "A2", 30, 8)
    w.other(10)
    w.scan("d1", {"libz": "1.2.0"}, 9)                 # late, accepted after a day-10 request
    r_wd = withdraw(api, "A1", 10, key="rk-wd")
    ok(r_wd)
    w.m.withdraw("A1", 10)
    first["wd"] = r_wd
    kept["wd"] = (lambda k: withdraw(api, "A1", 10, key=k))
    err(first["refused"], 409, "not_exposed")
    h = w.m.high
    before = {(a, k): (exposures_known(api, a, k)) for a in range(h + 1) for k in range(a, h + 1)}
    adv = (ok(api.get("/advisories/A1", OPS)), ok(api.get("/advisories/A2", OPS)))
    hard_restart()
    api.c.close()
    a2 = Api()
    w.api = a2
    for (a, k), v in before.items():
        assert exposures_known(a2, a, k) == v, (a, k)
    assert (ok(a2.get("/advisories/A1", OPS)), ok(a2.get("/advisories/A2", OPS))) == adv
    for name, fn in kept.items():
        fn2 = {"late": lambda k: a2.scan("d2", {"libz": "1.0.0"}, 4, key=k),
               "amend": lambda k: amend(a2, "A1", 8, severity=20, key=k),
               "flag": lambda k: flag(a2, "A2", 8, since=3, key=k),
               "accept": lambda k: accept(a2, "d1", "A2", 30, 8, token=T1, key=k),
               "refused": lambda k: accept(a2, "d2", "NOPE", 30, 8, key=k),
               "wd": lambda k: withdraw(a2, "A1", 10, key=k)}[name]
        r = fn2("rk-" + name)
        assert (r.status_code, r.json()) == (first[name].status_code, first[name].json()), name
    err(withdraw(a2, "A1", 10), 409, "withdrawn")
    err(a2.release("libz", "1.3.0", 9), 409, "stale_time")
    w.all_reads()
    a2.close()
