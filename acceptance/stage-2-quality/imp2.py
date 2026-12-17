"""Time POST /_test/import (limit 10 s, stage-1 §2) on large exports. A measuring tool, not the sealed suite.

  imp2.py URL tool SEED          world_2 largest quarter played against URL, then export / import x3
  imp2.py URL rescan SEED ECOS   300 deployments x 30 packages, every one rescanned with changed versions
                                 on each of 180 days; ECOS = "mixed" (random, 4 ecosystems, short text)
                                 or "crane" (all crane, 64-character versions: the hot shape)
Prints export size, each import time, and whether summary / an exposures page match after import."""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import random
import sys
import time

import httpx

SIM = os.environ.get("SIM_DIR", "/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/"
                                "challenges/exposure/test")
sys.path.insert(0, SIM)
import world_2  # noqa: E402

OPS, FEED, SCAN = "opsk1", "feedk1", "scank1"


def hdr(tok, key=None):
    h = {"Authorization": "Bearer " + tok}
    if key:
        h["Idempotency-Key"] = key
    return h


def check_import(c, label):
    before = (c.get("/summary", headers=hdr(OPS_TOK)).json(),
              c.get("/exposures", params={"limit": 500}, headers=hdr(OPS_TOK)).json())
    t0 = time.perf_counter()
    doc = c.get("/_test/export", timeout=60).content
    t_exp = time.perf_counter() - t0
    out = {"label": label, "export_mb": round(len(doc) / 1e6, 1), "export_s": round(t_exp, 2), "imports_s": []}
    for _ in range(3):
        t0 = time.perf_counter()
        r = c.post("/_test/import", content=doc, headers={"Content-Type": "application/json"}, timeout=60)
        out["imports_s"].append(round(time.perf_counter() - t0, 2))
        assert r.status_code == 204, (r.status_code, r.text[:200])
    after = (c.get("/summary", headers=hdr(OPS_TOK)).json(),
             c.get("/exposures", params={"limit": 500}, headers=hdr(OPS_TOK)).json())
    out["same_after"] = before == after
    out["load"] = os.getloadavg()[0]
    print(json.dumps(out), flush=True)


OPS_TOK = OPS


def tool(url, seed):
    global OPS_TOK
    q = world_2.make_quarter(seed, **world_2.largest()) if hasattr(world_2, "largest") else None
    if q is None:
        import world_1
        q = world_2.make_quarter(seed, **world_1.largest())
    svc = world_2.Http(url)
    w = world_2.World(q, svc, 2)
    t0 = time.perf_counter()
    w.play()
    print(json.dumps({"played_s": round(time.perf_counter() - t0, 1), "loss": w.result.loss,
                      "slowest": round(svc.slowest, 3)}), flush=True)
    OPS_TOK = w.ops
    c = httpx.Client(base_url=url, timeout=20)
    check_import(c, "tool largest seed %d" % seed)


def crane_versions(rng):
    """30 crane versions, oldest first, 64 characters each."""
    out = []
    for i in range(30):
        head = "1:%d.0+dfsg." % (i + 1)
        out.append(head + "".join(rng.choice("abcdefghij") for _ in range(62 - len(head))) + "-1")
    return out


def mixed_versions(eco, i0):
    return {"plain": ["1.%d.0" % i for i in range(30)], "wren": ["2.%d.0" % i for i in range(30)],
            "heron": ["1.%d" % i for i in range(30)], "crane": ["1:%d.0-1" % i for i in range(30)]}[eco]


def rescan(url, seed, mode):
    rng = random.Random(seed)
    c = httpx.Client(base_url=url, timeout=20, limits=httpx.Limits(max_connections=16))
    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(20)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % 20), "criticality": rng.randint(1, 5),
             "windows": sorted(rng.sample(range(7), rng.randint(1, 7)))} for i in range(300)]
    r = c.post("/_test/reset", json={"teams": teams, "deployments": deps, "feed_token": FEED,
                                     "scanner_token": SCAN, "ops_token": OPS}, timeout=10)
    assert r.status_code == 204, r.text
    if mode in ("crane", "plain"):
        ecos = [mode] * 100
    else:
        ecos = [("plain", "wren", "heron", "crane")[i % 4] for i in range(100)]
    pkgs = [(e, ("p%02d-" % i) + "x" * (0 if mode == "mixed" else 60)) for i, e in enumerate(ecos)]
    plain_long = ["100000001.100000002.1000000%02d" % i for i in range(30)]
    vers = {pk: (crane_versions(rng) if mode == "crane" else plain_long if mode == "plain"
                 else mixed_versions(pk[0], 0)) for pk in pkgs}
    if mode == "plain":                      # a stage-1 service knows no "ecosystem" key
        pkgs_body = lambda e, n, **kw: {"package": n, **kw}  # noqa: E731
    else:
        pkgs_body = lambda e, n, **kw: {"ecosystem": e, "package": n, **kw}  # noqa: E731
    ex = cf.ThreadPoolExecutor(16)

    def post(path, tok, body):
        rr = c.post(path, json=body, headers=hdr(tok, "k%x" % rng.getrandbits(48)))
        assert rr.status_code in (200, 201), (path, rr.status_code, rr.text[:200])
        return rr
    list(ex.map(lambda a: post(*a), [("/releases", FEED, pkgs_body(e, n, version=v, day=0))
                                    for (e, n) in pkgs for v in vers[(e, n)]]))
    advs = []
    for k in range(600):
        e, n = pkgs[k % 100]
        vs = vers[(e, n)]
        rg = []
        for j in range(10):
            a = rng.randrange(0, 29)
            rg.append({"introduced": vs[a], "fixed": vs[a + 1]})
        advs.append(("/advisories", FEED, dict(advisory_id="ADV-%03d" % k, **pkgs_body(e, n), ranges=rg, severity=rng.randint(1, 10) * 10,
                                       likelihood=rng.randint(1, 1000), day=0)))
    list(ex.map(lambda a: post(*a), advs))
    runs = {d["deployment_id"]: dict((pk, rng.randrange(30)) for pk in rng.sample(pkgs, 30)) for d in deps}
    t0 = time.perf_counter()
    for day in range(180):
        items = []
        for d, rn in runs.items():
            for pk in rn:
                rn[pk] = (rn[pk] + 1 + rng.randrange(28)) % 30      # every package changes every day
            items.append(("/deployments/%s/scans" % d, SCAN,
                          {"day": day, "packages": [pkgs_body(e, n, version=vers[(e, n)][i])
                                                    for (e, n), i in sorted(rn.items())]}))
        list(ex.map(lambda a: post(*a), items))
        if day % 30 == 0:
            print("day", day, round(time.perf_counter() - t0), flush=True)
    ex.shutdown()
    check_import(c, "rescan %s seed %d" % (mode, seed))


if __name__ == "__main__":
    u, m = sys.argv[1], sys.argv[2]
    if m == "tool":
        tool(u, int(sys.argv[3]))
    else:
        rescan(u, int(sys.argv[3]), sys.argv[4])
