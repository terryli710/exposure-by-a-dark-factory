"""Generate stage-3 export fixtures for the stage-4 "Upgrades" tests, from the accepted stage-3 service (c609a23).

Usage: gen_s3_fixtures.py <base-url> <out-dir>
Writes s3_small.json and s3_random.json: the world, every keyed request with its response, the export document as
text, what GET reads answered at export time, and the as_of reads of every day. Not part of the sealed suite's run;
its outputs are (fixtures/)."""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_s2_fixtures import ECOV, FEED, OPS, SCAN, T1, T2, R, Rec, W  # noqa: E402


def _asof(r, high):
    out = {}
    for a in range(high + 1):
        ex, after = [], None
        while True:
            p = {"limit": 500, "as_of": a}
            if after:
                p["after"] = after
            j = r.get("/exposures", OPS, p)
            ex += j["exposures"]
            if not j["has_more"]:
                break
            after = ex[-1]["deployment_id"] + "/" + ex[-1]["advisory_id"]
        out[str(a)] = {"exposures": ex, "summary": r.get("/summary", OPS, {"as_of": a})}
    return out


def small(base):
    r = Rec(base, W([{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
                     {"deployment_id": "d2", "team_id": "t1", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
                     {"deployment_id": "d3", "team_id": "t2", "criticality": 5, "windows": [1]}]))
    Q = lambda p, i=None, f=None: {"package": p, "range": R(i, f)}  # noqa: E731
    r.post("/releases", FEED, {"package": "libz", "version": "1.0.0", "day": 0})
    r.post("/releases", FEED, {"package": "libz", "version": "1.2.0", "day": 0})
    r.post("/releases", FEED, {"package": "libz", "version": "2.0.0", "day": 0})
    r.post("/releases", FEED, {"package": "worker", "version": "1.0.0", "day": 0, "requires": [Q("libz", None, "2.0.0")]})
    r.post("/releases", FEED, {"package": "app", "version": "1.0.0", "day": 0, "requires": [Q("worker", "1.0.0")]})
    r.post("/releases", FEED, {"ecosystem": "heron", "package": "hz", "version": "1.0", "day": 0})
    r.post("/releases", FEED, {"ecosystem": "heron", "package": "hz", "version": "2.0", "day": 0})
    r.post("/advisories", FEED, {"advisory_id": "A1", "package": "libz", "ranges": [R(None, "1.2.0")],
                                 "severity": 95, "likelihood": 10, "day": 1})
    r.post("/advisories", FEED, {"advisory_id": "AH", "ecosystem": "heron", "package": "hz", "ranges": [R(None, "2.0")],
                                 "severity": 60, "likelihood": 10, "day": 1})
    sc = lambda d, day, pk: r.post("/deployments/%s/scans" % d, SCAN, {"day": day, "packages": [  # noqa: E731
        dict({"package": p, "version": v}, **({"ecosystem": e} if e else {})) for e, p, v in pk]})
    sc("d1", 2, [(None, "libz", "1.0.0"), (None, "worker", "1.0.0"), (None, "app", "1.0.0")])
    sc("d2", 2, [(None, "libz", "1.0.0"), ("heron", "hz", "1.0")])
    sc("d3", 3, [("heron", "hz", "1.0")])
    r.post("/plans", OPS, {"day": 3, "slots": 2})
    r.post("/advisories/A1/exploited", FEED, {"day": 4})
    r.post("/advisories/A1/exploited", FEED, {"day": 4})                            # 409 already_exploited
    r.post("/deployments/d1/changes", OPS, {"day": 5, "criticality": 4})
    r.post("/freezes", OPS, {"deployment_id": "d2", "from": 6, "until": 7, "day": 5})
    r.post("/yanks", FEED, {"package": "libz", "version": "2.0.0", "day": 5})
    r.post("/tokens", OPS, {"team_id": "t1", "token": "t1-new", "day": 5})
    sc("d2", 6, [(None, "libz", "1.2.0"), ("heron", "hz", "1.0")])
    r.post("/plans", OPS, {"day": 7, "slots": 1})
    r.post("/releases", FEED, {"package": "x", "version": "1.0.0", "day": 2})       # stale
    sc("d1", 9, [(None, "libz", "1.0.0"), (None, "worker", "1.0.0")])
    r.post("/releases", FEED, {"package": "libz", "version": "1.3.0", "day": 10})
    out = r.finish(["A1", "AH"], {"t1": "t1-new", "t2": T2})
    out["asof"] = _asof(r, 10)
    return out


def rand(base, seed=31):
    rng = random.Random(seed)
    deps = [{"deployment_id": "dep%d" % i, "team_id": rng.choice(["t1", "t2"]), "criticality": rng.randint(1, 5),
             "windows": rng.sample(range(7), rng.randint(1, 4))} for i in range(6)]
    r = Rec(base, W(deps))
    pkgs = [(e, n) for e in ECOV for n in ("pa", "pb", "pc")]
    rel = {p: [] for p in pkgs}
    body = lambda p, **kw: dict({"ecosystem": p[0], "package": p[1]}, **kw)  # noqa: E731
    day, advs = 0, []
    for _ in range(300):
        if rng.random() < 0.25:
            day += rng.randint(1, 2)
        op = rng.random()
        if op < 0.2:
            p = rng.choice(pkgs)
            v = rng.choice(ECOV[p[0]])
            b = body(p, version=v, day=day)
            if rng.random() < 0.4:
                q = rng.choice([x for x in pkgs if x[0] == p[0] and x != p])
                vs = ECOV[q[0]]
                b["requires"] = [{"package": q[1], "range": R(rng.choice([None, vs[0]]), rng.choice([None, vs[-1]]))}]
            if r.post("/releases", FEED, b).status_code == 201:
                rel[p].append(v)
        elif op < 0.3:
            p = rng.choice(pkgs)
            vs = ECOV[p[0]]
            i = rng.randrange(len(vs) - 1)
            rg = [R(rng.choice([None, vs[i]]), rng.choice([vs[rng.randrange(i + 1, len(vs))], None]))]
            aid = "ADV-%d" % len(advs)
            r.post("/advisories", FEED, body(p, advisory_id=aid, ranges=rg, severity=rng.randint(0, 100),
                                             likelihood=rng.randint(0, 1000), day=day))
            advs.append(aid)
        elif op < 0.35 and advs:
            r.post("/advisories/%s/exploited" % rng.choice(advs), FEED, {"day": day})
        elif op < 0.4:
            p = rng.choice(pkgs)
            if rel[p]:
                r.post("/yanks", FEED, body(p, version=rng.choice(rel[p]), day=day))
        elif op < 0.45:
            f = day + rng.randint(0, 3)
            r.post("/freezes", OPS, {"deployment_id": rng.choice(deps)["deployment_id"], "from": f,
                                     "until": f + rng.randint(0, 2), "day": day})
        elif op < 0.72:
            d = rng.choice(deps)["deployment_id"]
            pk = [body(p, version=rng.choice(rel[p])) for p in rng.sample(pkgs, rng.randint(0, 6)) if rel[p]]
            r.post("/deployments/%s/scans" % d, SCAN, {"day": day, "packages": pk})
        elif op < 0.77:
            r.post("/deployments/%s/changes" % rng.choice(deps)["deployment_id"], OPS,
                   {"day": day, "criticality": rng.randint(1, 5)})
        elif op < 0.9:
            r.post("/plans", OPS, {"day": day, "slots": rng.choice([0, 1, 2, 5, 50])})
        else:
            day += 1
    out = r.finish(advs, {"t1": T1, "t2": T2})
    out["asof"] = _asof(r, out["observe"]["summary"]["day"])
    return out


if __name__ == "__main__":
    base, outdir = sys.argv[1], sys.argv[2]
    for name, fn in (("s3_small", small), ("s3_random", rand)):
        doc = fn(base)
        with open(os.path.join(outdir, name + ".json"), "w") as f:
            json.dump(doc, f, sort_keys=True)
        print(name, len(doc["calls"]), "calls, day", doc["observe"]["summary"]["day"])
