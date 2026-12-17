"""(timing_spare: variant of timing_wide for bcbb4a1's preventive step: advisories only on p00-p09 and only
over [1.0.0, 1.5.0), so few pairs close anything and ~8,800 pairs are eligible for spare slots.)
Timing on data built against 9158280's planner: a fixed numpy/Python cost per candidate
(deployment, package) pair, so make every one of the 300 x 30 = 9,000 pairs a candidate.

Shape inside §2: 100 packages with 30 releases each (3,000), 6 advisories per package (600), all
severity 95, exploited; advisory k of a package: [1.0.0, 1.(20+k).0) plus nine 1-wide ranges above it,
so every version below 1.20.0 is inside all six. 300 deployments, criticality 5, all windows, each
running 30 packages at versions below 1.20.0: 54,000 open exposures. Plans with slots 1000, 999, 1
while 50 reads run; each plan checked: exactly `slots` upgrades (9,000 candidates), each one to a newer
released version outside every range of at least one of the pair's advisories (it closes one).

usage: timing_wide.py --url URL"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import time

import httpx

FEED, SCAN, OPS = "feedtok1", "scantok1", "opstok1"


def V(s):
    return tuple(int(x) for x in s.split("."))


def main():
    """Fill, then time."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    args = ap.parse_args()
    c = httpx.Client(base_url=args.url, timeout=30, limits=httpx.Limits(max_connections=60))
    n = [0]
    worst = {}

    def note(kind, dt):
        worst[kind] = max(worst.get(kind, 0), dt)

    def post(path, tok, body, kind=None):
        n[0] += 1
        t0 = time.perf_counter()
        r = c.post(path, json=body, headers={"Authorization": "Bearer " + tok,
                                              "Idempotency-Key": f"w{n[0]}"})
        note(kind or ("POST " + path.split("/")[1]), time.perf_counter() - t0)
        return r

    def get(path, params=None, kind=None):
        t0 = time.perf_counter()
        r = c.get(path, params=params, headers={"Authorization": "Bearer " + OPS})
        note(kind or ("GET " + path.split("/")[1]), time.perf_counter() - t0)
        assert r.status_code == 200, r.text
        return r

    def par(fn, items, k=16):
        with cf.ThreadPoolExecutor(k) as ex:
            return list(ex.map(lambda it: fn(*it), items))

    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(20)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % 20), "criticality": 5,
             "windows": list(range(7))} for i in range(300)]
    assert c.post("/_test/reset", json={"teams": teams, "deployments": deps, "feed_token": FEED,
                                        "scanner_token": SCAN, "ops_token": OPS}).status_code == 204
    pk = ["p%02d" % i for i in range(100)]
    rel = [("/releases", FEED, {"package": p, "version": "1.%d.0" % v, "day": 0})
           for p in pk for v in range(30)]
    assert {r.status_code for r in par(post, rel)} == {201}
    ranges = {}
    advs = []
    for p in pk:
        for k in range(6):
            if pk.index(p) >= 10:
                continue
            rg = [("1.0.0", "1.5.0")]
            ranges[(p, k)] = [(V(a), V(b)) for a, b in rg]
            advs.append(("/advisories", FEED, {
                "advisory_id": "A-%s-%d" % (p, k), "package": p, "severity": 95, "likelihood": 500,
                "ranges": [{"introduced": a, "fixed": b} for a, b in rg], "day": 0}))
    assert {r.status_code for r in par(post, advs)} == {201}
    assert {r.status_code for r in par(post, [("/advisories/A-%s-%d/exploited" % (p, k), FEED, {"day": 1})
                                               for p in pk[:10] for k in range(6)])} == {200}
    runs = {}
    scans = []
    for i, d in enumerate(deps):
        pkgs = [(pk[(i + j) % 100], "1.%d.0" % ((i + 3 * j) % 20)) for j in range(30)]
        runs[d["deployment_id"]] = dict(pkgs)
        scans.append((f"/deployments/{d['deployment_id']}/scans", SCAN,
                      {"day": 1, "packages": [{"package": p, "version": v} for p, v in pkgs]}))
    assert {r.status_code for r in par(post, scans)} == {200}
    s = get("/summary").json()
    print(json.dumps({"filled": s}), flush=True)
    closing = {(d, p) for d, m in runs.items() for p, v in m.items() if (p, 0) in ranges and V(v) < (1, 5, 0)}
    assert s["open_exposures"] == 6 * len(closing), (s, len(closing))
    for day, slots in ((2, 1000), (3, 999), (4, 1)):
        reads = [("/summary", None, "GET summary under plan")] * 12 + \
                [("/exposures", {"limit": 500}, "GET exposures under plan")] * 12 + \
                [("/deployments/dep-%03d" % i, None, "GET deployment under plan") for i in range(12)] + \
                [("/advisories/A-p%02d-0" % (i % 10), None, "GET advisory under plan") for i in range(13)]
        with cf.ThreadPoolExecutor(51) as ex:
            fp = ex.submit(post, "/plans", OPS, {"day": day, "slots": slots}, "POST plans")
            futs = [ex.submit(get, *r) for r in reads]
            p = fp.result()
            for f in futs:
                f.result()
        assert p.status_code == 201, p.text
        ups = p.json()["plan"]["upgrades"]
        pairs = {(u["deployment_id"], u["package"]) for u in ups}
        assert len(ups) == slots == len(pairs), (slots, len(ups), len(pairs))
        if slots >= len(closing):
            assert closing <= pairs, ("rule 4", len(closing - pairs))
        for u in ups:
            cur = V(runs[u["deployment_id"]][u["package"]])
            new = V(u["version"])
            assert new > cur and new <= (1, 29, 0), u
        print(json.dumps({"day": day, "slots": slots, "closing_pairs": len(closing),
                          "preventive": sum(1 for u in ups if (u["deployment_id"], u["package"]) not in closing),
                          "to_newest": sum(1 for u in ups if u["version"] == "1.29.0")}), flush=True)
        # the plan changes nothing: scans stay as they were (rule 1)
    t0 = time.perf_counter()
    doc = c.get("/_test/export").content
    note("export", time.perf_counter() - t0)
    t0 = time.perf_counter()
    r = c.post("/_test/import", content=doc, headers={"Content-Type": "application/json"})
    note("import", time.perf_counter() - t0)
    assert r.status_code == 204, r.text
    print(json.dumps({"requests": n[0], "export_bytes": len(doc),
                      "slowest_s": {k: round(v, 3) for k, v in sorted(worst.items())}}), flush=True)


if __name__ == "__main__":
    main()
