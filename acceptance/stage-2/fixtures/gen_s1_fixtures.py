"""Generate stage-1 export fixtures for the stage-2 "Upgrades" tests, from the accepted stage-1 service (c7e3534).

Usage: gen_s1_fixtures.py <base-url> <out-dir>
Writes s1_small.json, s1_random.json and s1_full.json.gz: the world, every keyed request with its response, the
export document as text, and what GET reads answered at export time. Not part of the sealed suite's run; its
outputs are (fixtures/)."""
import gzip
import json
import random
import sys

import httpx

FEED, SCAN, OPS = "feed-tok", "scan-tok", "ops-tok"
T1, T2 = "team1-tok", "team2-tok"


def vkey(v):
    return tuple(int(x) for x in v.split("."))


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
        key = "g%d" % self.n
        r = self.c.post(path, json=body, headers={"Authorization": "Bearer " + token, "Idempotency-Key": key})
        if keep:
            self.calls.append({"method": "POST", "path": path, "token": token, "key": key, "body": body,
                               "status": r.status_code, "response": r.json()})
        return r

    def exposures(self):
        out, after = [], None
        while True:
            p = {"limit": 500}
            if after:
                p["after"] = after
            j = self.c.get("/exposures", params=p, headers={"Authorization": "Bearer " + OPS}).json()
            out += j["exposures"]
            if not j["has_more"]:
                return out
            after = out[-1]["deployment_id"] + "/" + out[-1]["advisory_id"]

    def finish(self, advs, team_tokens):
        g = lambda p, t=OPS: self.c.get(p, headers={"Authorization": "Bearer " + t}).json()  # noqa: E731
        obs = {"exposures": self.exposures(),
               "summary": g("/summary"),
               "deployments": {d["deployment_id"]: g("/deployments/" + d["deployment_id"])
                               for d in self.w["deployments"]},
               "advisories": {a: g("/advisories/" + a) for a in sorted(advs)},
               "team_exposures": {}}
        for team, tok in team_tokens.items():
            obs["team_exposures"][team] = self.c.get("/exposures", params={"limit": 500},
                                                     headers={"Authorization": "Bearer " + tok}).json()
        r = self.c.get("/_test/export")
        assert r.status_code == 200
        return {"world": self.w, "calls": self.calls, "export": r.text, "observe": obs}


def small(base):
    w = {"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}],
         "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
                         {"deployment_id": "d2", "team_id": "t1", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
                         {"deployment_id": "d3", "team_id": "t2", "criticality": 5, "windows": [1]}],
         "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}
    r = Rec(base, w)
    R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
    r.post("/releases", FEED, {"package": "libz", "version": "1.0.0", "day": 0})
    r.post("/releases", FEED, {"package": "libz", "version": "1.2.0", "day": 0})
    r.post("/releases", FEED, {"package": "libz", "version": "2.0.0", "day": 1})
    r.post("/releases", FEED, {"package": "zed", "version": "0.9.0", "day": 1})
    r.post("/releases", FEED, {"package": "zed", "version": "1.0.0", "day": 1})
    r.post("/advisories", FEED, {"advisory_id": "A1", "package": "libz", "ranges": [R(None, "2.0.0")],
                                 "severity": 95, "likelihood": 100, "day": 2})
    r.post("/advisories", FEED, {"advisory_id": "A2", "package": "zed", "ranges": [R("0.9.0", "1.0.0")],
                                 "severity": 50, "likelihood": 7, "day": 2})
    r.post("/advisories", FEED, {"advisory_id": "A3", "package": "nope", "ranges": [R(None, None)],
                                 "severity": 10, "likelihood": 1, "day": 2})
    r.post("/deployments/d1/scans", SCAN, {"day": 3, "packages": [{"package": "libz", "version": "1.0.0"},
                                                                 {"package": "zed", "version": "0.9.0"}]})
    r.post("/deployments/d2/scans", SCAN, {"day": 3, "packages": [{"package": "zed", "version": "0.9.0"}]})
    r.post("/deployments/d3/scans", SCAN, {"day": 3, "packages": [{"package": "libz", "version": "1.2.0"}]})
    r.post("/advisories/A1/exploited", FEED, {"day": 4})
    r.post("/deployments/d1/changes", OPS, {"day": 5, "criticality": 4, "windows": [5, 2]})
    r.post("/deployments/d2/changes", T1, {"day": 5, "criticality": 2})
    r.post("/tokens", OPS, {"team_id": "t1", "token": "t1-new", "day": 5})
    r.post("/plans", OPS, {"day": 5, "slots": 2})
    r.post("/plans", OPS, {"day": 7, "slots": 1})
    # refusals that complete: replayed exactly as well
    r.post("/releases", FEED, {"package": "libz", "version": "1.0.0", "day": 7})
    r.post("/advisories/A1/exploited", FEED, {"day": 7})
    r.post("/plans", OPS, {"day": 7, "slots": 3})
    r.post("/tokens", OPS, {"team_id": "t2", "token": "t1-new", "day": 7})
    r.post("/releases", FEED, {"package": "libz", "version": "3.0.0", "day": 3})       # stale
    r.post("/deployments/d3/scans", SCAN, {"day": 40, "packages": [{"package": "libz", "version": "1.2.0"}]})
    return r.finish(["A1", "A2", "A3"], {"t1": "t1-new", "t2": T2})


def _ver(rng):
    return "%d.%d.%d" % (rng.randint(0, 2), rng.choice([0, 1, 9, 10]), rng.randint(0, 2))


def rand(base, seed=11):
    rng = random.Random(seed)
    teams = [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}]
    deps = [{"deployment_id": "dep%d" % i, "team_id": rng.choice(["t1", "t2"]),
             "criticality": rng.randint(1, 5), "windows": rng.sample(range(7), rng.randint(1, 4))} for i in range(6)]
    w = {"teams": teams, "deployments": deps, "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}
    r = Rec(base, w)
    pkgs = ["pa", "pb", "pc", "pd"]
    rel = {p: set() for p in pkgs}
    day, nadv, advs, planned = 0, 0, [], set()
    for _ in range(260):
        if rng.random() < 0.25:
            day += rng.randint(1, 4)
        op = rng.random()
        if op < 0.2:
            p, v = rng.choice(pkgs), _ver(rng)
            if r.post("/releases", FEED, {"package": p, "version": v, "day": day}).status_code == 201:
                rel[p].add(v)
        elif op < 0.32:
            p = rng.choice(pkgs)
            vs = sorted(rel[p] | {_ver(rng), _ver(rng)}, key=vkey)
            rg = []
            for _ in range(rng.randint(1, 3)):
                a, b = sorted(rng.sample(vs, 2), key=vkey)
                if a == b:
                    b = None
                rg.append({"introduced": rng.choice([a, None]), "fixed": rng.choice([b, b, None])})
            aid = "ADV-%d" % nadv
            nadv += 1
            r.post("/advisories", FEED, {"advisory_id": aid, "package": p, "ranges": rg,
                                         "severity": rng.randint(0, 100), "likelihood": rng.randint(0, 1000),
                                         "day": day})
            advs.append(aid)
        elif op < 0.38 and advs:
            r.post("/advisories/%s/exploited" % rng.choice(advs), FEED, {"day": day})
        elif op < 0.68:
            d = rng.choice(deps)["deployment_id"]
            pk = [{"package": p, "version": rng.choice(sorted(rel[p]))}
                  for p in rng.sample(pkgs, rng.randint(0, 4)) if rel[p]]
            r.post("/deployments/%s/scans" % d, SCAN, {"day": day, "packages": pk})
        elif op < 0.74:
            d = rng.choice(deps)["deployment_id"]
            r.post("/deployments/%s/changes" % d, OPS, {"day": day, "criticality": rng.randint(1, 5)})
        elif op < 0.9:
            res = r.post("/plans", OPS, {"day": day, "slots": rng.choice([0, 1, 2, 5, 50])})
            if res.status_code == 201:
                planned.add(day)
                for u in res.json()["plan"]["upgrades"]:
                    if rng.random() < 0.7:
                        dep = u["deployment_id"]
                        cur = {x["package"]: x["version"] for x in
                               r.c.get("/deployments/" + dep, headers={"Authorization": "Bearer " + OPS}
                                       ).json()["deployment"]["packages"]}
                        cur[u["package"]] = u["version"]
                        r.post("/deployments/%s/scans" % dep, SCAN,
                               {"day": day, "packages": [{"package": p, "version": v} for p, v in cur.items()]})
        else:
            day += 1
    return r.finish(advs, {"t1": T1, "t2": T2})


def full(base, seed=5):
    """Stage-1 full size (§2): 20 teams, 300 deployments x 30 packages, 3000 releases, 600 advisories x 10 ranges."""
    rng = random.Random(seed)
    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(20)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % 20), "criticality": rng.randint(1, 5),
             "windows": sorted(rng.sample(range(7), rng.randint(1, 3)))} for i in range(300)]
    w = {"teams": teams, "deployments": deps, "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}
    r = Rec(base, w)
    pkgs = ["pkg-%02d" % i for i in range(100)]
    vers = {p: sorted({"%d.%d.%d" % (rng.randint(0, 3), rng.randint(0, 12), rng.randint(0, 20)) for _ in range(40)},
                      key=vkey)[:30] for p in pkgs}
    for p in pkgs:
        for v in vers[p]:
            r.post("/releases", FEED, {"package": p, "version": v, "day": 0}, keep=False)
    for d in deps:
        r.post("/deployments/%s/scans" % d["deployment_id"], SCAN,
               {"day": 0, "packages": [{"package": p, "version": rng.choice(vers[p][:20])}
                                       for p in rng.sample(pkgs, 30)]}, keep=False)
    for k in range(600):
        p = rng.choice(pkgs)
        vs = vers[p]
        rg = []
        for _ in range(10):
            i = rng.randrange(len(vs) - 1)
            j = rng.randrange(i + 1, len(vs))
            rg.append({"introduced": vs[i], "fixed": vs[j]})
        r.post("/advisories", FEED, {"advisory_id": "ADV-%03d" % k, "package": p, "ranges": rg,
                                     "severity": rng.randint(0, 100), "likelihood": rng.randint(0, 1000),
                                     "day": k // 10}, keep=False)
    for k in range(0, 600, 7):
        r.post("/advisories/ADV-%03d/exploited" % k, FEED, {"day": 60}, keep=k % 3 == 0)
    for day in range(60, 90):
        r.post("/plans", OPS, {"day": day, "slots": rng.randint(5, 60)}, keep=day % 5 == 0)
    obs = r.finish([], {})
    obs["observe"]["deployments"] = {d: obs["observe"]["deployments"][d] for d in ("dep-000", "dep-157", "dep-299")}
    return obs


def main():
    base, out = sys.argv[1], sys.argv[2]
    for name, fn in (("s1_small.json", small), ("s1_random.json", rand)):
        with open("%s/%s" % (out, name), "w") as f:
            json.dump(fn(base), f, sort_keys=True)
    with gzip.open("%s/s1_full.json.gz" % out, "wt") as f:
        json.dump(full(base), f, sort_keys=True)


if __name__ == "__main__":
    main()
