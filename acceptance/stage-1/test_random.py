"""Random sequences compared with the reference model: §1 rules 1-5, §9, §10, §11 together."""
import random

import pytest

from lib import OPS, T1, T2, Model, ok, err, vkey, world


def _ver(rng):
    return "%d.%d.%d" % (rng.randint(0, 2), rng.choice([0, 1, 9, 10]), rng.randint(0, 2))


def _ranges(rng, versions):
    out = []
    for _ in range(rng.randint(1, 3)):
        a, b = sorted(rng.sample(versions, 2), key=vkey) if len(versions) > 1 else (versions[0], None)
        if a == b or (b is not None and not vkey(a) < vkey(b)):
            b = None
        out.append({"introduced": rng.choice([a, None, a]), "fixed": rng.choice([b, b, None])})
    return out


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5, 6])
def test_random_sequence_matches_model(raw_api, seed):
    """§1 rules 1-5; §9 opened_day/fix_by/version/exploited/overdue; §10 plan rules; §11 summary exactness;
    §8 changes from their day on."""
    api = raw_api
    rng = random.Random(seed)
    teams = [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}]
    deps = [{"deployment_id": "dep%d" % i, "team_id": rng.choice(["t1", "t2"]),
             "criticality": rng.randint(1, 5), "windows": rng.sample(range(7), rng.randint(1, 4))}
            for i in range(6)]
    w = world(teams=teams, deps=deps)
    api.reset(w)
    m = Model(w)
    pkgs = ["pa", "pb", "pc", "pd"]
    day = 0
    nadv = 0
    planned = set()
    for step in range(220):
        if rng.random() < 0.25:
            day += rng.randint(1, 4)
        op = rng.random()
        if op < 0.2:
            p, v = rng.choice(pkgs), _ver(rng)
            r = api.release(p, v, day)
            if v in m.releases.get(p, ()):
                assert r.status_code == 409
            else:
                ok(r, 201); m.release(p, v, day)
        elif op < 0.32:
            p = rng.choice(pkgs)
            vs = sorted(m.releases.get(p, set()) | {_ver(rng), _ver(rng)}, key=vkey)
            aid = "ADV-%d" % nadv
            nadv += 1
            rg = _ranges(rng, vs)
            sev = rng.choice([0, 39, 40, 69, 70, 89, 90, 100, rng.randint(0, 100)])
            ok(api.advisory(aid, p, rg, sev, day), 201)
            m.advisory(aid, p, rg, sev, day)
        elif op < 0.38 and m.adv:
            aid = rng.choice(sorted(m.adv))
            r = api.exploited(aid, day)
            if m.adv[aid]["exploited_day"] is None:
                ok(r, 200); m.exploited(aid, day)
            else:
                err(r, 409, "already_exploited")
        elif op < 0.68:
            d = rng.choice(sorted(m.deps))
            runs = {}
            for p in rng.sample(pkgs, rng.randint(0, len(pkgs))):
                if m.releases.get(p):
                    runs[p] = rng.choice(sorted(m.releases[p]))
            ok(api.scan(d, runs, day), 200)
            m.scan(d, runs, day)
        elif op < 0.74:
            d = rng.choice(sorted(m.deps))
            f = {}
            if rng.random() < 0.6:
                f["criticality"] = rng.randint(1, 5)
            if not f or rng.random() < 0.5:
                f["windows"] = rng.sample(range(7), rng.randint(1, 7))
            j = ok(api.change(d, day, **f), 200)["deployment"]
            m.change(d, day, **f)
            assert j["criticality"] == m.deps[d]["criticality"]
            assert sorted(j["windows"]) == sorted(m.deps[d]["windows"])
        elif op < 0.86:
            slots = rng.choice([0, 1, 2, 3, 5, 1000])
            r = api.plan(day, slots)
            if day in planned:
                err(r, 409, "already_planned")
                continue
            p = ok(r, 201)["plan"]
            planned.add(day)
            assert p["day"] == day and p["slots"] == slots
            bad = m.check_plan(day, slots, p["upgrades"])
            assert not bad, bad
            # carry out a random subset of the plan
            by = {}
            for u in p["upgrades"]:
                if rng.random() < 0.7:
                    by.setdefault(u["deployment_id"], []).append(u)
            for d, ups in sorted(by.items()):
                runs = dict(m.runs[d])
                for u in ups:
                    runs[u["package"]] = u["version"]
                ok(api.scan(d, runs, day), 200)
                m.scan(d, runs, day)
        else:
            # a team deploys on its own (any released version, maybe a downgrade)
            d = rng.choice(sorted(m.deps))
            runs = dict(m.runs[d])
            if runs:
                p = rng.choice(sorted(runs))
                runs[p] = rng.choice(sorted(m.releases[p]))
                ok(api.scan(d, runs, day), 200)
                m.scan(d, runs, day)
        if step % 20 == 19:
            got = api.exposures_all(limit=rng.choice([1, 3, 100]))
            assert got == m.exposures()
            assert api.summary() == m.summary()
            assert api.exposures_all(token=T1) == m.exposures(team="t1")
            for d in m.deps:
                rec = ok(api.get("/deployments/" + d, OPS))["deployment"]
                assert rec["packages"] == [{"package": p, "version": v} for p, v in sorted(m.runs[d].items())]
                assert rec["criticality"] == m.deps[d]["criticality"]
    got = api.exposures_all()
    assert got == m.exposures()
    assert api.summary() == m.summary()
    for aid, a in m.adv.items():
        assert ok(api.get("/advisories/" + aid, OPS))["advisory"] == a
