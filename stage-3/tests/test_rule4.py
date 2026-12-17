"""Rules 3 and 4 of plans against a brute-force oracle on small random worlds, and the
exact completion search on the traps of fix request F2 (aa61f7b). In-process, inside
the image (numpy):
docker run --rm -v "$PWD/stage-3/tests:/srv/tests" exposure-s3 python -m unittest tests.test_rule4
"""
import itertools
import json
import random
import tempfile
import unittest

from app import api, planner, service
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


if __name__ == "__main__":
    unittest.main()
