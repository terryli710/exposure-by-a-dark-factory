"""Stage-2 "Plans": shared slots, rules 3 and 4 counting slots, with yanks and freezes; random sequences against
the oracle (lib.Model)."""
import random

import pytest

from lib import OPS, Model, err, ok, world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
ALLW = [0, 1, 2, 3, 4, 5, 6]


def _deps(n, windows=ALLW):
    return [{"deployment_id": "d%02d" % i, "team_id": "t1", "criticality": 1 + i % 5, "windows": windows}
            for i in range(n)]


class W:
    """Drive the service and the oracle together."""

    def __init__(self, api, deps):
        self.api = api
        w = world(deps=deps)
        api.reset(w)
        self.m = Model(w)

    def release(self, eco, p, v, day):
        ok(self.api.release(p, v, day, eco=eco), 201)
        self.m.release((eco, p) if eco != "plain" else p, v, day)

    def advisory(self, aid, eco, p, rg, sev, day):
        ok(self.api.advisory(aid, p, rg, sev, day, eco=eco), 201)
        self.m.advisory(aid, (eco, p) if eco != "plain" else p, rg, sev, day)

    def scan(self, d, runs, day):
        ok(self.api.scan(d, runs, day), 200)
        self.m.scan(d, runs, day)

    def yank(self, eco, p, v, day):
        ok(self.api.yank(p, v, day, eco=eco), 200)
        self.m.yank((eco, p) if eco != "plain" else p, v, day)

    def freeze(self, d, f, u, day):
        ok(self.api.freeze(d, f, u, day), 201)
        self.m.freeze(d, f, u, day)

    def plan(self, day, slots):
        p = ok(self.api.plan(day, slots), 201)["plan"]
        assert p["day"] == day and p["slots"] == slots
        bad = self.m.check_plan(day, slots, p["upgrades"])
        assert not bad, "\n".join(bad[:10])
        return p["upgrades"]


def _key(u):
    return (u["deployment_id"], u["ecosystem"], u["package"])


def test_shared_slot_example(raw_api):
    """"Upgrades of heron libz to 2.0 on d1, d2 and d3 take one slot; an upgrade of heron libz to 2.1 on d4 takes a
    second, and one of crane libz to 2.0 a third." Here at most three slots can be used (heron 2.0, heron 2.1,
    crane 2.0), so with 4 slots rule 4 requires all five upgrades; with 3 the plan is checked by the rules."""
    w = W(raw_api, _deps(5))
    for v in ("1.0", "2.0", "2.1"):
        w.release("heron", "libz", v, 0)
    for v in ("1.0", "2.0"):
        w.release("crane", "libz", v, 0)
    for i in range(3):
        w.scan("d%02d" % i, {("heron", "libz"): "1.0"}, 0)
    w.scan("d03", {("heron", "libz"): "2.0"}, 0)
    w.scan("d04", {("crane", "libz"): "1.0"}, 0)
    w.advisory("AH", "heron", "libz", [R(None, "2.0")], 95, 0)
    w.advisory("AH2", "heron", "libz", [R("2.0", "2.1")], 95, 0)
    w.advisory("AC", "crane", "libz", [R(None, "2.0")], 95, 0)
    ups = w.plan(0, 4)
    w.plan(1, 3)
    w.plan(2, 1)
    assert {_key(u) for u in ups} == {("d00", "heron", "libz"), ("d01", "heron", "libz"), ("d02", "heron", "libz"),
                                      ("d03", "heron", "libz"), ("d04", "crane", "libz")}


@pytest.mark.parametrize("eco,v1,v2", [("wren", "1.0.0", "2.0.0"), ("heron", "1.0", "2.0"), ("crane", "1.0", "2.0")])
def test_one_slot_many_deployments(raw_api, eco, v1, v2):
    """"In a plan, the upgrades of one wren, heron or crane package to the same version take one slot together, on
    however many deployments." Rule 4 with slots: one slot used of two, so no closable pair may be left (Q4)."""
    w = W(raw_api, _deps(12))
    w.release(eco, "p", v1, 0)
    w.release(eco, "p", v2, 0)
    for i in range(12):
        w.scan("d%02d" % i, {(eco, "p"): v1}, 0)
    w.advisory("A1", eco, "p", [R(None, v2)], 60, 0)
    ups = w.plan(0, 2)
    assert len(ups) == 12
    ups = w.plan(1, 1)       # one slot is enough for all twelve; any subset is allowed with every slot used
    assert 1 <= len(ups) <= 12


def test_plain_upgrade_takes_own_slot(raw_api):
    """"Each upgrade of a plain package takes a slot of its own." Rule 4: with candidates left, every slot is used."""
    w = W(raw_api, _deps(5))
    w.release("plain", "p", "1.0.0", 0)
    w.release("plain", "p", "2.0.0", 0)
    for i in range(5):
        w.scan("d%02d" % i, {"p": "1.0.0"}, 0)
    w.advisory("A1", "plain", "p", [R(None, "2.0.0")], 60, 0)
    assert len(w.plan(0, 3)) == 3
    assert len(w.plan(1, 5)) == 5
    assert len(w.plan(2, 9)) == 5
    assert w.plan(3, 0) == []


def test_slots_count_distinct_versions(raw_api):
    """Rule 3 as changed: "A plan's upgrades take at most slots slots". Two target versions of one wren package are
    two slots; same version written differently is one (Q4 "same-version class")."""
    w = W(raw_api, _deps(6))
    for v in ("1.0.0", "1.1.0", "2.0.0+a"):
        w.release("wren", "p", v, 0)
    for i in range(3):
        w.scan("d%02d" % i, {("wren", "p"): "1.0.0"}, 0)
    for i in range(3, 6):
        w.scan("d%02d" % i, {("wren", "p"): "1.1.0"}, 0)
    w.advisory("A1", "wren", "p", [R("1.0.0", "1.1.0")], 90, 0)      # 1.1.0 or 2.0.0 closes it
    w.advisory("A2", "wren", "p", [R("1.1.0", "2.0.0")], 90, 0)      # only 2.0.0 closes it
    for day, slots in ((0, 1), (1, 2), (2, 3)):
        ups = w.plan(day, slots)
        assert len({(u["package"], u["version"].split("+")[0]) for u in ups}) <= slots


def test_rule4_frozen_and_yanked_are_not_candidates(raw_api):
    """Rule 4 counts only upgrades "allowed by 3": a frozen deployment or a yanked release does not oblige the plan
    to use a slot."""
    w = W(raw_api, _deps(3))
    w.release("heron", "p", "1.0", 0)
    w.release("heron", "p", "2.0", 0)
    w.release("heron", "q", "1.0", 0)
    w.release("heron", "q", "3.0", 0)
    w.scan("d00", {("heron", "p"): "1.0"}, 0)
    w.scan("d01", {("heron", "q"): "1.0"}, 0)
    w.advisory("AP", "heron", "p", [R(None, "2.0")], 95, 0)
    w.advisory("AQ", "heron", "q", [R(None, "3.0")], 95, 0)
    w.freeze("d00", 1, 1, 0)
    w.yank("heron", "q", "3.0", 1)
    assert w.plan(1, 5) == []
    ups = w.plan(2, 5)
    assert {_key(u) for u in ups} == {("d00", "heron", "p")}


def test_upgrade_must_be_newer_by_order_not_text(raw_api):
    """Rule 3 "only to a released version newer than the one it runs", in the ecosystem's order: a deployment that
    runs 2.0.0 (released as 2.0) is not upgraded to 2.0."""
    w = W(raw_api, _deps(2))
    for v in ("2.0", "2.0.post1", "3.0"):
        w.release("heron", "p", v, 0)
    w.scan("d00", {("heron", "p"): "2.0.0"}, 0)
    w.advisory("A1", "heron", "p", [R(None, "3.0")], 95, 0)
    ups = w.plan(0, 2)
    assert [(_key(u)) for u in ups] == [("d00", "heron", "p")]


ECO_VERSIONS = {
    "plain": ["1.0.0", "1.1.0", "1.2.0", "2.0.0", "2.1.0", "3.0.0"],
    "wren": ["1.0.0-rc.1", "1.0.0", "1.1.0+b", "2.0.0-alpha", "2.0.0", "3.0.0"],
    "heron": ["1.0.dev1", "1.0", "1.0.post1", "2.0rc1", "2.0", "1!0.1"],
    "crane": ["1.0~rc1", "1.0", "1.0-1", "1.1", "2:0.1", "2:0.1-1"],
}


@pytest.mark.parametrize("seed", range(6))
def test_random_ecosystem_sequences(raw_api, seed):
    """Random sequences over four ecosystems with yanks, freezes, changes and plans; every plan is checked against
    rules 3 and 4 as changed by stage 2, and exposures and summary against the oracle."""
    rng = random.Random(seed)
    api = raw_api
    deps = [{"deployment_id": "d%d" % i, "team_id": "t1" if i % 2 else "t2", "criticality": rng.randint(1, 5),
             "windows": sorted(rng.sample(range(7), rng.randint(1, 4)))} for i in range(8)]
    w = W(api, deps)
    pkgs = [(e, n) for e in ECO_VERSIONS for n in ("a", "b")]
    day, planned, nadv = 0, set(), 0
    for _ in range(140):
        op = rng.random()
        e, n = rng.choice(pkgs)
        pk = (e, n) if e != "plain" else n
        if op < 0.22:
            v = rng.choice(ECO_VERSIONS[e])
            if w.m.released_as(pk, v) is None:
                w.release(e, n, v, day)
        elif op < 0.32:
            vs = ECO_VERSIONS[e]
            i = rng.randrange(len(vs) - 1)
            j = rng.randrange(i + 1, len(vs))
            rg = [R(rng.choice([None, vs[i]]), vs[j])]
            w.advisory("A%d" % nadv, e, n, rg, rng.choice([20, 50, 75, 95]), day)
            nadv += 1
        elif op < 0.52:
            d = rng.choice(deps)["deployment_id"]
            runs = {}
            for q in rng.sample(pkgs, rng.randint(0, 4)):
                qk = q if q[0] != "plain" else q[1]
                rel = sorted(w.m.releases.get(qk, ()))
                if rel:
                    runs[qk] = rng.choice(rel)
            w.scan(d, runs, day)
        elif op < 0.57:
            rel = sorted(w.m.releases.get(pk, set()) - w.m.yanked.get(pk, set()))
            if rel:
                w.yank(e, n, rng.choice(rel), day)
        elif op < 0.62:
            d = rng.choice(deps)["deployment_id"]
            f = day + rng.randint(0, 3)
            w.freeze(d, f, f + rng.randint(0, 3), day)
        elif op < 0.65 and w.m.adv:
            aid = rng.choice(sorted(w.m.adv))
            if w.m.adv[aid]["exploited_day"] is None:
                ok(api.exploited(aid, day))
                w.m.exploited(aid, day)
        elif op < 0.9:
            if day not in planned:
                planned.add(day)
                ups = w.plan(day, rng.choice([0, 1, 1, 2, 3, 5, 20]))
                if rng.random() < 0.7:          # teams carry out the plan, the scanner reports it
                    by = {}
                    for u in ups:
                        by.setdefault(u["deployment_id"], []).append(u)
                    for d, us in sorted(by.items()):
                        runs = dict(w.m.runs[d])
                        for u in us:
                            runs[u["package"] if u["ecosystem"] == "plain" else (u["ecosystem"], u["package"])] = \
                                u["version"]
                        w.scan(d, runs, day)
            else:
                err(api.plan(day, 1), 409, "already_planned")
        else:
            day += rng.randint(1, 2)
        if rng.random() < 0.1:
            got = api.exposures_all()
            exp = w.m.exposures()
            assert got == exp
            assert api.summary() == w.m.summary()
    assert api.exposures_all() == w.m.exposures()
    assert api.summary() == w.m.summary()
    for d in deps:
        assert ok(api.get("/deployments/" + d["deployment_id"], OPS))["deployment"]["packages"] == \
            w.m.packages_record(d["deployment_id"])
