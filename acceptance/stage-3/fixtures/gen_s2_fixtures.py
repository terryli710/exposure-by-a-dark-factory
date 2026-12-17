"""Generate stage-2 export fixtures for the stage-3 "Upgrades" tests, from the accepted stage-2 service (05f0c74).

Usage: gen_s2_fixtures.py <base-url> <out-dir>
Writes s2_small.json, s2_random.json and s2_full.json.gz: the world, every keyed request with its response, the
export document as text, and what GET reads answered at export time. Not part of the sealed suite's run; its
outputs are (fixtures/)."""
import gzip
import json
import random
import sys

import httpx

FEED, SCAN, OPS = "feed-tok", "scan-tok", "ops-tok"
T1, T2 = "team1-tok", "team2-tok"
R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


class Rec:
    def __init__(self, base, w):
        self.c = httpx.Client(base_url=base, timeout=60)
        self.calls = []
        self.n = 0
        self.w = w
        r = self.c.post("/_test/reset", json=w)
        assert r.status_code == 204, r.text

    def post(self, path, token, body, keep=True):
        self.n += 1
        key = "h%d" % self.n
        r = self.c.post(path, json=body, headers={"Authorization": "Bearer " + token, "Idempotency-Key": key})
        if keep:
            self.calls.append({"method": "POST", "path": path, "token": token, "key": key, "body": body,
                               "status": r.status_code, "response": r.json()})
        return r

    def get(self, path, tok=OPS, params=None):
        return self.c.get(path, params=params, headers={"Authorization": "Bearer " + tok}).json()

    def exposures(self, tok=OPS):
        out, after = [], None
        while True:
            p = {"limit": 500}
            if after:
                p["after"] = after
            j = self.get("/exposures", tok, p)
            out += j["exposures"]
            if not j["has_more"]:
                return out
            after = out[-1]["deployment_id"] + "/" + out[-1]["advisory_id"]

    def finish(self, advs, team_tokens, deps=None):
        deps = deps or [d["deployment_id"] for d in self.w["deployments"]]
        obs = {"exposures": self.exposures(), "summary": self.get("/summary"),
               "deployments": {d: self.get("/deployments/" + d) for d in deps},
               "advisories": {a: self.get("/advisories/" + a) for a in sorted(advs)},
               "team_exposures": {t: self.exposures(tok) for t, tok in team_tokens.items()}}
        r = self.c.get("/_test/export")
        assert r.status_code == 200
        return {"world": self.w, "calls": self.calls, "export": r.text, "observe": obs}


def W(deps):
    return {"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}], "deployments": deps,
            "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}


def small(base):
    r = Rec(base, W([{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
                     {"deployment_id": "d2", "team_id": "t1", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
                     {"deployment_id": "d3", "team_id": "t2", "criticality": 5, "windows": [1]}]))
    for e, vs in (("heron", ("1.0", "2.0", "2.1")), ("crane", ("1.0", "2.0", "1:0.5")), ("wren", ("1.0.0", "2.0.0+b"))):
        for v in vs:
            r.post("/releases", FEED, {"ecosystem": e, "package": "libz", "version": v, "day": 0})
    for v in ("1.0.0", "2.0.0"):
        r.post("/releases", FEED, {"package": "libz", "version": v, "day": 0})
    r.post("/releases", FEED, {"package": "api", "version": "1.0.0", "day": 0})
    r.post("/advisories", FEED, {"advisory_id": "AH", "ecosystem": "heron", "package": "libz",
                                 "ranges": [R(None, "2.0")], "severity": 95, "likelihood": 10, "day": 1})
    r.post("/advisories", FEED, {"advisory_id": "AC", "ecosystem": "crane", "package": "libz",
                                 "ranges": [R(None, "2.0")], "severity": 60, "likelihood": 10, "day": 1})
    r.post("/advisories", FEED, {"advisory_id": "AW", "ecosystem": "wren", "package": "libz",
                                 "ranges": [R(None, "2.0.0")], "severity": 30, "likelihood": 10, "day": 1})
    r.post("/advisories", FEED, {"advisory_id": "AP", "package": "libz", "ranges": [R(None, "2.0.0")],
                                 "severity": 80, "likelihood": 10, "day": 1})
    sc = lambda d, day, pk: r.post("/deployments/%s/scans" % d, SCAN, {"day": day, "packages": [  # noqa: E731
        dict({"package": p, "version": v}, **({"ecosystem": e} if e else {})) for e, p, v in pk]})
    sc("d1", 2, [("heron", "libz", "1.0"), ("crane", "libz", "1.0"), (None, "libz", "1.0.0"), (None, "api", "1.0.0")])
    sc("d2", 2, [("heron", "libz", "1.0.0"), ("wren", "libz", "1.0.0+x")])
    sc("d3", 2, [("crane", "libz", "0:1.0-0")])
    r.post("/yanks", FEED, {"ecosystem": "crane", "package": "libz", "version": "2.0.0", "day": 3})
    r.post("/yanks", FEED, {"ecosystem": "crane", "package": "libz", "version": "2.00", "day": 3})    # refused
    r.post("/freezes", OPS, {"deployment_id": "d2", "from": 4, "until": 6, "day": 3})
    r.post("/freezes", T1, {"deployment_id": "d3", "from": 4, "until": 6, "day": 3})                 # 404
    r.post("/plans", OPS, {"day": 3, "slots": 2})
    r.post("/advisories/AH/exploited", FEED, {"day": 4})
    r.post("/deployments/d1/changes", OPS, {"day": 5, "criticality": 4, "windows": [5, 2]})
    r.post("/tokens", OPS, {"team_id": "t1", "token": "t1-new", "day": 5})
    sc("d2", 6, [("heron", "libz", "2.0"), ("wren", "libz", "1.0.0")])
    r.post("/plans", OPS, {"day": 7, "slots": 1})
    r.post("/releases", FEED, {"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 7})  # refused
    r.post("/releases", FEED, {"package": "x", "version": "1.0.0", "day": 2})                          # stale
    sc("d3", 12, [("crane", "libz", "1.0")])
    return r.finish(["AH", "AC", "AW", "AP"], {"t1": "t1-new", "t2": T2})


ECOV = {"plain": ["1.0.0", "1.1.0", "1.10.0", "2.0.0", "2.1.0"], "wren": ["1.0.0-rc.1", "1.0.0", "1.1.0", "2.0.0-a", "2.0.0"],
        "heron": ["1.0", "1.1.dev0", "1.1", "2.0rc1", "2!0.1"], "crane": ["1.0~b1", "1.0", "1.0-1", "1.10", "2:0.1"]}


def rand(base, seed=12):
    rng = random.Random(seed)
    deps = [{"deployment_id": "dep%d" % i, "team_id": rng.choice(["t1", "t2"]), "criticality": rng.randint(1, 5),
             "windows": rng.sample(range(7), rng.randint(1, 4))} for i in range(6)]
    r = Rec(base, W(deps))
    pkgs = [(e, n) for e in ECOV for n in ("pa", "pb")]
    rel = {p: [] for p in pkgs}
    body = lambda p, **kw: dict({"ecosystem": p[0], "package": p[1]}, **kw)  # noqa: E731
    day, advs = 0, []
    for _ in range(300):
        if rng.random() < 0.25:
            day += rng.randint(1, 3)
        op = rng.random()
        if op < 0.2:
            p = rng.choice(pkgs)
            v = rng.choice(ECOV[p[0]])
            if r.post("/releases", FEED, body(p, version=v, day=day)).status_code == 201:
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
        elif op < 0.7:
            d = rng.choice(deps)["deployment_id"]
            pk = [body(p, version=rng.choice(rel[p])) for p in rng.sample(pkgs, rng.randint(0, 5)) if rel[p]]
            r.post("/deployments/%s/scans" % d, SCAN, {"day": day, "packages": pk})
        elif op < 0.75:
            r.post("/deployments/%s/changes" % rng.choice(deps)["deployment_id"], OPS,
                   {"day": day, "criticality": rng.randint(1, 5)})
        elif op < 0.9:
            res = r.post("/plans", OPS, {"day": day, "slots": rng.choice([0, 1, 2, 5, 50])})
            if res.status_code == 201:
                by = {}
                for u in res.json()["plan"]["upgrades"]:
                    by.setdefault(u["deployment_id"], []).append(u)
                for dep, ups in by.items():
                    cur = r.get("/deployments/" + dep)["deployment"]["packages"]
                    m = {(x["ecosystem"], x["package"]): x["version"] for x in cur}
                    for u in ups:
                        m[(u["ecosystem"], u["package"])] = u["version"]
                    r.post("/deployments/%s/scans" % dep, SCAN,
                           {"day": day, "packages": [body(p, version=v) for p, v in m.items()]})
        else:
            day += 1
    return r.finish(advs, {"t1": T1, "t2": T2})


def full(base, seed=6):
    """Stage-2 full size (§2): 300 deployments x 30 packages in four ecosystems, 3000 releases, 600 advisories x 10
    ranges, yanks and freezes, 90 days."""
    rng = random.Random(seed)
    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(20)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % 20), "criticality": rng.randint(1, 5),
             "windows": sorted(rng.sample(range(7), rng.randint(1, 3)))} for i in range(300)]
    r = Rec(base, {"teams": teams, "deployments": deps, "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS})
    ecos = list(ECOV)
    pkgs = [(ecos[i % 4], "pkg-%02d" % i) for i in range(100)]
    fmt = {"plain": lambda i: "1.%d.0" % i, "wren": lambda i: "1.%d.0-rc.1" % i if i % 2 else "1.%d.0" % i,
           "heron": lambda i: "1.%d" % i, "crane": lambda i: "1:%d.0-1" % i}
    vers = {p: [fmt[p[0]](i) for i in range(30)] for p in pkgs}
    body = lambda p, **kw: dict({"ecosystem": p[0], "package": p[1]}, **kw)  # noqa: E731
    for p in pkgs:
        for v in vers[p]:
            r.post("/releases", FEED, body(p, version=v, day=0), keep=False)
    for d in deps:
        r.post("/deployments/%s/scans" % d["deployment_id"], SCAN,
               {"day": 0, "packages": [body(p, version=rng.choice(vers[p][:20])) for p in rng.sample(pkgs, 30)]},
               keep=False)
    for k in range(600):
        p = rng.choice(pkgs)
        vs = vers[p]
        rg = []
        for _ in range(10):
            i = rng.randrange(len(vs) - 1)
            rg.append(R(vs[i], vs[rng.randrange(i + 1, len(vs))]))
        r.post("/advisories", FEED, body(p, advisory_id="ADV-%03d" % k, ranges=rg, severity=rng.randint(0, 100),
                                         likelihood=rng.randint(0, 1000), day=k // 10), keep=False)
    for k in range(0, 600, 7):
        r.post("/advisories/ADV-%03d/exploited" % k, FEED, {"day": 60}, keep=k % 3 == 0)
    for i in range(0, 100, 3):
        r.post("/yanks", FEED, body(pkgs[i], version=vers[pkgs[i]][25], day=60), keep=i % 9 == 0)
    for i in range(0, 300, 4):
        r.post("/freezes", OPS, {"deployment_id": "dep-%03d" % i, "from": 70, "until": 75, "day": 60}, keep=i % 20 == 0)
    for day in range(60, 90):
        r.post("/plans", OPS, {"day": day, "slots": rng.randint(5, 60)}, keep=day % 5 == 0)
    return r.finish([], {}, deps=["dep-000", "dep-157", "dep-299"])


def main():
    base, out = sys.argv[1], sys.argv[2]
    for name, fn in (("s2_small.json", small), ("s2_random.json", rand)):
        with open("%s/%s" % (out, name), "w") as f:
            json.dump(fn(base), f, sort_keys=True)
    with gzip.open("%s/s2_full.json.gz" % out, "wt") as f:
        json.dump(full(base), f, sort_keys=True)


if __name__ == "__main__":
    main()
