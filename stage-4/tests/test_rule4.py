"""Rules 3 and 4 of plans against a brute-force oracle on small random worlds, and the
exact completion search on the traps of fix request F2 (aa61f7b). In-process, inside
the image (numpy):
docker run --rm -v "$PWD/stage-3/tests:/srv/tests" exposure-s3 python -m unittest tests.test_rule4
"""
import itertools
import json
import random
import tempfile
import time
import unittest

from app import api, complete, planner, service
from app.rule3 import in_range

ECOS = ("plain", "heron")


class World:
    def __init__(self, deps):
        self.dir = tempfile.TemporaryDirectory()
        self.svc = service.Service(self.dir.name)
        self.svc.reset({"teams": [{"team_id": "t", "token": "tok-t"}],
                        "deployments": [{"deployment_id": d, "team_id": "t", "criticality": 1,
                                         "windows": [0, 1, 2, 3, 4, 5, 6]} for d in deps],
                        "feed_token": "tok-f", "scanner_token": "tok-s", "ops_token": "tok-o"})
        self.n = 0

    def call(self, path, body, tok):
        self.n += 1
        headers = [("Authorization", f"Bearer {tok}"), ("Idempotency-Key", f"k{self.n}")]
        status, payload, text = api.handle(self.svc, "POST", path, headers,
                                           json.dumps(body).encode())
        out = payload if payload is not None else (json.loads(text) if text else None)
        assert status in (200, 201), (path, body, status, out)
        return out

    def close(self):
        self.dir.cleanup()


def _allowed(state, dep, new):
    """Rule 3's requirement check, written apart from app/rule3.py: every requirement
    of a package that moves, and every requirement on a package that moves, holds."""
    run = dep.packages
    after = dict(run)
    after.update(new)
    for x, vx in after.items():
        for y, rng in state.requirements(x, vx):
            if x not in new and y not in new:
                continue
            if y not in after:
                if x in new:
                    return False
                continue
            if not in_range(rng, after[y]):
                return False
    return True


def _cost(units, sets):
    extra, seen = 0, set()
    for pkg, ver in sets.items():
        if pkg[0] == "plain":
            extra += 1
        elif (pkg, ver) not in units and (pkg, ver) not in seen:
            seen.add((pkg, ver))
            extra += 1
    return extra


def _check_plan(test, state, upgrades, slots):
    """Rule 3 for the plan; rule 4 by trying every set on every deployment."""
    text_key = {(p, t): v for p, by in state.release_text.items() for v, t in by.items()}
    plan = {}
    for u in upgrades:
        pkg = (u["ecosystem"], u["package"])
        plan.setdefault(u["deployment_id"], {})[pkg] = text_key[(pkg, u["version"])]
    units = {(p, v) for ups in plan.values() for p, v in ups.items() if p[0] != "plain"}
    used = sum(1 for ups in plan.values() for p in ups if p[0] == "plain") + len(units)
    test.assertLessEqual(used, slots)
    for dep_id, ups in plan.items():
        dep = state.deployments[dep_id]
        test.assertTrue(_allowed(state, dep, ups), (dep_id, ups))
        for p, v in ups.items():
            test.assertGreater(v, dep.packages[p])
            test.assertNotIn(v, state.yanked.get(p, ()))
    if used >= slots:
        return
    room = slots - used
    for dep_id in state.dep_order:
        dep = state.deployments[dep_id]
        fixed = plan.get(dep_id, {})
        free = [p for p in dep.packages if p not in fixed]
        choices = []
        for p in free:
            rel = state.releases[p]
            yanked = state.yanked.get(p, ())
            choices.append([None] + [v for v in rel if v > dep.packages[p] and v not in yanked])
        for combo in itertools.product(*choices):
            new = {p: v for p, v in zip(free, combo) if v is not None}
            if not new:
                continue
            closes = any(not any(in_range(r, new[p]) for r in state.advisories[a].ranges)
                         for p in new for a in state.open[dep_id].get(p, {}))
            if not closes or _cost(units, new) > room:
                continue
            if _allowed(state, dep, {**fixed, **new}):
                test.fail(f"rule 4: {dep_id} could add {new} with {room} slots left")


def _random_world(rng, n_deps=3, n_pkgs=5, n_vers=4):
    deps = [f"d{i}" for i in range(n_deps)]
    w = World(deps)
    pkgs = [(rng.choice(ECOS), f"p{i}") for i in range(n_pkgs)]
    vers = [f"1.{k}.0" for k in range(n_vers)]
    for eco, name in pkgs:
        for k, v in enumerate(vers):
            reqs = []
            if k > 0 or rng.random() < 0.3:
                others = [q for q in pkgs if q[1] != name and q[0] == eco]
                for q in rng.sample(others, min(len(others), rng.choice((0, 1, 1, 2, 3)))):
                    a = rng.choice([None] + vers)
                    b = rng.choice([None] + vers)
                    if a is not None and b is not None and vers.index(b) <= vers.index(a):
                        b = None
                    reqs.append({"package": q[1], "range": {"introduced": a, "fixed": b}})
            w.call("/releases", {"ecosystem": eco, "package": name, "version": v, "day": 0,
                                 "requires": reqs}, "tok-f")
    for eco, name in pkgs:
        if rng.random() < 0.2:
            w.call("/yanks", {"ecosystem": eco, "package": name,
                              "version": rng.choice(vers[1:]), "day": 0}, "tok-f")
    for d in deps:
        run = rng.sample(pkgs, rng.randint(2, n_pkgs))
        w.call(f"/deployments/{d}/scans",
               {"day": 0, "packages": [{"ecosystem": e, "package": n,
                                        "version": rng.choice(vers[:2])} for e, n in run]},
               "tok-s")
    for i, (eco, name) in enumerate(pkgs):
        if rng.random() < 0.7:
            fixed = rng.choice(vers[1:])
            w.call("/advisories", {"advisory_id": f"A{i}", "ecosystem": eco, "package": name,
                                   "severity": rng.randint(1, 100), "likelihood": 1, "day": 0,
                                   "ranges": [{"introduced": None, "fixed": fixed}]}, "tok-f")
    return w


class Rule4Oracle(unittest.TestCase):
    def test_random_worlds_against_brute_force(self):
        rng = random.Random(7)
        for case in range(120):
            w = _random_world(rng)
            try:
                for day, slots in ((1, rng.randint(1, 4)), (2, 1), (3, 9)):
                    st = w.svc.state
                    ups = planner.plan(st, day, slots)
                    with self.subTest(case=case, day=day, slots=slots):
                        _check_plan(self, st, ups, slots)
            finally:
                w.close()

    def test_random_worlds_with_only_the_exact_search(self):
        """The forced-move search settles nothing: every pair goes to complete.Solver."""
        old = planner.QUICK_NODES
        planner.QUICK_NODES = 0
        try:
            self.test_random_worlds_against_brute_force()
        finally:
            planner.QUICK_NODES = old

    def test_random_worlds_with_only_the_learning_search(self):
        """Neither the forced-move search nor the arc-consistent search settles anything:
        every question goes to cdcl.CDCL."""
        old = planner.QUICK_NODES, complete.MAC_NODES
        planner.QUICK_NODES = complete.MAC_NODES = 0
        try:
            self.test_random_worlds_against_brute_force()
        finally:
            planner.QUICK_NODES, complete.MAC_NODES = old

    def test_random_worlds_with_the_learning_search_alone(self):
        """As above with the local search (lsearch.py) off too: cdcl.CDCL alone stays
        exact, so whatever the local search does not find is still found."""
        old = planner.QUICK_NODES, complete.MAC_NODES, complete.LS_STEPS
        planner.QUICK_NODES = complete.MAC_NODES = complete.LS_STEPS = 0
        try:
            self.test_random_worlds_against_brute_force()
        finally:
            planner.QUICK_NODES, complete.MAC_NODES, complete.LS_STEPS = old


class Rule4Traps(unittest.TestCase):
    def test_version_past_the_three_best(self):
        """Tester's case 2 (F2): only libz 2.0.0 is allowed with app; the ranked phase
        tries the three versions with the least weight left, so rule 4 must find it."""
        w = World(["d1"])
        try:
            for v in ("1.0.0", "2.0.0", "4.0.0", "5.0.0", "6.0.0"):
                w.call("/releases", {"package": "libz", "version": v, "day": 0}, "tok-f")
            w.call("/releases", {"package": "app", "version": "1.0.0", "day": 0, "requires": [
                {"package": "libz", "range": {"introduced": None, "fixed": "3.0.0"}}]}, "tok-f")
            w.call("/deployments/d1/scans", {"day": 0, "packages": [
                {"package": "libz", "version": "1.0.0"},
                {"package": "app", "version": "1.0.0"}]}, "tok-s")
            w.call("/advisories", {"advisory_id": "A1", "package": "libz", "severity": 50,
                                   "likelihood": 1, "day": 0,
                                   "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "tok-f")
            self.assertEqual([(u["package"], u["version"])
                              for u in planner.plan(w.svc.state, 1, 1)], [("libz", "2.0.0")])
            # the same with the clocks at zero: the completion does not depend on them here
            old = planner.COMPLETE_SECONDS, planner.RANKED_SECONDS
            planner.COMPLETE_SECONDS = planner.RANKED_SECONDS = 0
            try:
                ups = planner.plan(w.svc.state, 2, 1)
            finally:
                planner.COMPLETE_SECONDS, planner.RANKED_SECONDS = old
            self.assertEqual([(u["package"], u["version"]) for u in ups], [("libz", "2.0.0")])
        finally:
            w.close()

    def test_dead_chain_then_a_pair(self):
        """Tester's case 1 (F2), small: q0..q5 form a chain that every upgrade forces
        down to a package nobody runs; d9 also runs pa and pb, which must move together."""
        deps = [f"d{i}" for i in range(10)]
        w = World(deps)
        try:
            qs = [f"q{i}" for i in range(6)]
            for i, q in enumerate(qs):
                for k in range(12):
                    reqs = []
                    if k:
                        reqs = [{"package": qs[(i + j) % 6],
                                 "range": {"introduced": f"1.0.{k}", "fixed": f"1.0.{k + 3}"}}
                                for j in range(1, 4)]
                        if i == 5:
                            reqs[0] = {"package": "ghost",
                                       "range": {"introduced": None, "fixed": None}}
                    w.call("/releases", {"package": q, "version": f"1.0.{k}", "day": 0,
                                         "requires": reqs}, "tok-f")
            pa = {"package": "pa", "range": {"introduced": None, "fixed": "1.0.1"}}
            pb = {"package": "pa", "range": {"introduced": "1.0.1", "fixed": None}}
            w.call("/releases", {"package": "pa", "version": "1.0.0", "day": 0}, "tok-f")
            w.call("/releases", {"package": "pa", "version": "1.0.1", "day": 0}, "tok-f")
            w.call("/releases", {"package": "pb", "version": "1.0.0", "day": 0,
                                 "requires": [pa]}, "tok-f")
            w.call("/releases", {"package": "pb", "version": "1.0.1", "day": 0,
                                 "requires": [pb]}, "tok-f")
            for i, d in enumerate(deps):
                run = [{"package": q, "version": f"1.0.{i % 3}"} for q in qs]
                if d == "d9":
                    run = run[:4] + [{"package": "pa", "version": "1.0.0"},
                                     {"package": "pb", "version": "1.0.0"}]
                w.call(f"/deployments/{d}/scans", {"day": 0, "packages": run}, "tok-s")
            for i, q in enumerate(qs):
                w.call("/advisories", {"advisory_id": f"A{i}", "package": q, "severity": 60,
                                       "likelihood": 1, "day": 0,
                                       "ranges": [{"introduced": None, "fixed": "1.0.9"}]},
                       "tok-f")
            w.call("/advisories", {"advisory_id": "P1", "package": "pa", "severity": 1,
                                   "likelihood": 1, "day": 0,
                                   "ranges": [{"introduced": None, "fixed": "1.0.1"}]}, "tok-f")
            for slots in (1000, 2):
                ups = planner.plan(w.svc.state, 1, slots)
                self.assertEqual(sorted((u["deployment_id"], u["package"], u["version"])
                                        for u in ups),
                                 [("d9", "pa", "1.0.1"), ("d9", "pb", "1.0.1")])
                _check_plan(self, w.svc.state, ups, slots)
        finally:
            w.close()


def _planted(seed, n=30, v=50, width=25, k=5, moved=12):
    """A planted random instance (fix G1 on 14ac806, built from its description): one
    deployment runs q00..q{n-1} at 1.0.0; each of v versions of each package requires k
    random others within a window of width% of the versions; a set of `moved` packages
    with q00 at upper-half versions is made allowed; an advisory on q00 covers only the
    version run. Returns (World, planted {package: version text})."""
    rng = random.Random(seed)
    names = [f"q{i:02d}" for i in range(n)]
    span = max(1, v * width // 100)
    chosen = [names[0]] + rng.sample(names[1:], moved - 1)
    at = {x: 0 for x in names}
    at.update({x: rng.randrange(v // 2, v) for x in chosen})
    reqs = {}
    for x in names:
        for i in range(v):
            r = {}
            for y in rng.sample([m for m in names if m != x], k):
                lo = rng.randrange(0, v - span + 1)
                r[y] = (lo, lo + span)
            reqs[(x, i)] = r
    for x in names:
        r = reqs[(x, at[x])]
        for y, (lo, hi) in list(r.items()):
            if (x in chosen or y in chosen) and not lo <= at[y] < hi:
                lo = max(0, min(at[y] - rng.randrange(span), v - span))
                r[y] = (lo, lo + span)
    w = World(["d1"])
    for x in names:
        for i in range(v):
            rq = [{"package": y, "range": {"introduced": f"1.0.{lo}",
                                           "fixed": f"1.0.{hi}" if hi < v else None}}
                  for y, (lo, hi) in reqs[(x, i)].items()]
            w.call("/releases", {"package": x, "version": f"1.0.{i}", "day": 0,
                                 "requires": rq}, "tok-f")
    w.call("/deployments/d1/scans", {"day": 0, "packages": [
        {"package": x, "version": "1.0.0"} for x in names]}, "tok-s")
    w.call("/advisories", {"advisory_id": "A1", "package": names[0], "severity": 50,
                           "likelihood": 1, "day": 0,
                           "ranges": [{"introduced": None, "fixed": "1.0.1"}]}, "tok-f")
    return w, {x: f"1.0.{at[x]}" for x in chosen}


class Rule4Planted(unittest.TestCase):
    """Fix G1 on 14ac806: planted random constraint instances, seeds 3-5, 50 and 90
    versions, 3/5/10 requirements per version. This is the shape of known limit KL1
    (NOTES.md, DECISIONS.md "Rule 4 completion"): the search may reach its clock before
    it finds the planted set, most often with 3 requirements per version, and on a
    slower machine also with 5. So the test holds what stays true there: every plan
    keeps rule 3 and answers within one second. How many planted sets were found is
    printed, not asserted."""

    def test_planted_instances(self):
        found = []
        for seed in (3, 4, 5):
            for v in (50, 90):
                for k in (3, 5, 10):
                    w, planted = _planted(seed, v=v, k=k)
                    try:
                        st = w.svc.state
                        dep = st.deployments["d1"]
                        tk = {(p, t): ver for p, by in st.release_text.items()
                              for ver, t in by.items()}
                        self.assertTrue(_allowed(st, dep, {("plain", x): tk[(("plain", x), t)]
                                                           for x, t in planted.items()}))
                        t0 = time.monotonic()
                        ups = planner.plan(st, 1, 1000)
                        took = time.monotonic() - t0
                        with self.subTest(seed=seed, v=v, k=k, took=took):
                            self.assertLess(took, 1.0)
                            moved = {(u["ecosystem"], u["package"]): tk[((u["ecosystem"],
                                     u["package"]), u["version"])] for u in ups}
                            self.assertTrue(_allowed(st, dep, moved))
                            if "q00" in {u["package"] for u in ups}:
                                found.append((seed, v, k))
                    finally:
                        w.close()
        print(f"\nRule4Planted (KL1): a set closing q00 found in {len(found)} of 18: {found}")


class Rule4LocalSearch(unittest.TestCase):
    """lsearch.py (KL1): what it answers keeps every pair and the room; it may answer
    None (then cdcl.CDCL runs), never a broken set."""

    def test_answers_keep_rule_3_and_the_room(self):
        from app import lsearch
        from app.complete import _Val, _compatible
        rng = random.Random(11)
        answered = 0
        for _ in range(300):
            names = [f"x{i}" for i in range(6)]
            dom, nbr = {}, {x: set() for x in names}
            for j, x in enumerate(names):
                vals = [_Val(0, False, {}, 0)]
                for ver in range(1, 5):
                    reqs = {}
                    for y in rng.sample([m for m in names if m != x], 2):
                        lo = rng.randrange(0, 4)
                        reqs[y] = (lo, lo + 2)
                        nbr[x].add(y)
                        nbr[y].add(x)
                    vals.append(_Val(ver, True, reqs, 1))
                dom[x] = vals if j else vals[1:]      # x0 must move
            room = rng.randrange(1, 6)
            got = lsearch.search(dom, nbr, room, time.monotonic() + 1, 2000)
            if got is None:
                continue
            answered += 1
            self.assertEqual(set(got), set(names))
            self.assertTrue(got["x0"].moved)
            self.assertLessEqual(sum(a.cost for a in got.values()), room)
            for x in names:
                self.assertIn(got[x], dom[x])
                for y in nbr[x]:
                    self.assertTrue(_compatible(x, got[x], y, got[y]))
        self.assertGreater(answered, 50)


class Rule4Starving(unittest.TestCase):
    def test_hard_deployment_does_not_starve_an_easy_one(self):
        """Tester's trap_cyc (on 14ac806), small: d0 and d1 run t and a ring q0..q{m-1}
        where closing t's exposure needs more slots than there are (the exact search
        cannot prove it within the clock); d9 needs one slot for libz 2.0.0. The cheap
        pass answers every deployment before any exact search, smallest first."""
        m = 29
        w = World(["d0", "d1", "d9"])
        try:
            qs = [f"q{i:02d}" for i in range(m)]
            ge2 = {"introduced": "2.0.0", "fixed": None}
            w.call("/releases", {"package": "t", "version": "1.0.0", "day": 0}, "tok-f")
            w.call("/releases", {"package": "t", "version": "2.0.0", "day": 0, "requires": [
                {"package": qs[0], "range": ge2}]}, "tok-f")
            for i, q in enumerate(qs):
                w.call("/releases", {"package": q, "version": "1.0.0", "day": 0}, "tok-f")
                w.call("/releases", {"package": q, "version": "2.0.0", "day": 0, "requires": [
                    {"package": qs[(i + 1) % m], "range": ge2}]}, "tok-f")
                w.call("/releases", {"package": q, "version": "3.0.0", "day": 0, "requires": [
                    {"package": qs[(i + 2) % m], "range": ge2}]}, "tok-f")
            for v in ("1.0.0", "2.0.0"):
                w.call("/releases", {"package": "libz", "version": v, "day": 0}, "tok-f")
            w.call("/releases", {"package": "libz", "version": "3.0.0", "day": 0,
                                 "requires": [{"package": "ghost", "range": ge2}]}, "tok-f")
            run = [{"package": "t", "version": "1.0.0"}] + [
                {"package": q, "version": "1.0.0"} for q in qs]
            for d in ("d0", "d1"):
                w.call(f"/deployments/{d}/scans", {"day": 0, "packages": run}, "tok-s")
            w.call("/deployments/d9/scans", {"day": 0, "packages": [
                {"package": "libz", "version": "1.0.0"}]}, "tok-s")
            w.call("/advisories", {"advisory_id": "AT", "package": "t", "severity": 90,
                                   "likelihood": 1, "day": 0,
                                   "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "tok-f")
            w.call("/advisories", {"advisory_id": "AZ", "package": "libz", "severity": 10,
                                   "likelihood": 1, "day": 0,
                                   "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "tok-f")
            t0 = time.monotonic()
            ups = planner.plan(w.svc.state, 1, 15)
            self.assertLess(time.monotonic() - t0, 0.9)
            self.assertEqual([(u["deployment_id"], u["package"], u["version"]) for u in ups],
                             [("d9", "libz", "2.0.0")])
        finally:
            w.close()


if __name__ == "__main__":
    unittest.main()
