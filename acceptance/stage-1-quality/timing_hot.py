"""Timing on data built against this planner's method (fedf8af: per pair, a Python loop over the
pair's open exposures plus numpy work over the package's releases; one global lock).

Shape inside §2: one package with 2,901 releases, 99 others with 1; all 600 advisories on the hot
package with 10 ranges each, severity 95 (7-day band) and exploited; 300 deployments, all windows,
each running a different hot version inside every range plus 29 other packages; day 30 so every
exposure is overdue. Then 50 simultaneous requests of each read kind while plans are asked for,
answers checked for shape and counts; and plans with slots 1000.

usage: timing_hot.py --url URL"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import time

import httpx

FEED, SCAN, OPS = "feedtok1", "scantok1", "opstok1"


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
                                              "Idempotency-Key": f"h{n[0]}"})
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
    t0 = time.perf_counter()
    assert c.post("/_test/reset", json={"teams": teams, "deployments": deps, "feed_token": FEED,
                                        "scanner_token": SCAN, "ops_token": OPS}).status_code == 204
    note("reset", time.perf_counter() - t0)
    hot = "hot"
    vers = ["1.%d.0" % i for i in range(2901)]
    others = ["pkg-%02d" % i for i in range(99)]
    rel = [("/releases", FEED, {"package": hot, "version": v, "day": 0}) for v in vers] + \
          [("/releases", FEED, {"package": p, "version": "1.0.0", "day": 0}) for p in others]
    assert {r.status_code for r in par(post, rel)} == {201}
    # versions 1.0.0 .. 1.2899.0 are inside every range; 1.2900.0 is outside all
    scans = [(f"/deployments/{d['deployment_id']}/scans", SCAN, {"day": 0, "packages": [
        {"package": hot, "version": "1.%d.0" % (i * 9)}] + [
        {"package": p, "version": "1.0.0"} for p in others[:29]]}) for i, d in enumerate(deps)]
    assert {r.status_code for r in par(post, scans)} == {200}
    advs = []
    for k in range(600):
        cuts = sorted({(k * 37 + j * 290) % 2900 for j in range(10)} | {0, 2900})
        rg = [{"introduced": "1.%d.0" % a, "fixed": "1.%d.0" % b} for a, b in zip(cuts, cuts[1:])]
        rg = rg[:9] + [{"introduced": rg[9]["introduced"], "fixed": "1.2900.0"}] if len(rg) > 10 else rg
        advs.append(("/advisories", FEED, {"advisory_id": "ADV-%03d" % k, "package": hot,
                                           "ranges": rg, "severity": 95, "likelihood": 500, "day": 0}))
    got = par(post, advs)
    assert {r.status_code for r in got} == {201}, got[0].text
    assert {r.status_code for r in par(post, [(f"/advisories/ADV-{k:03}/exploited", FEED, {"day": 1})
                                               for k in range(600)])} == {200}
    s = get("/summary").json()
    print(json.dumps({"filled": s}), flush=True)
    assert s["open_exposures"] == 180000, s
    # day 30: everything overdue. Advance the day with a plan of 0 slots.
    assert post("/plans", OPS, {"day": 30, "slots": 0}).status_code == 201
    s = get("/summary").json()
    assert s["overdue"] == 180000 and s["exploited_open"] == 180000, s
    for day, slots in ((31, 1000), (32, 999), (33, 1)):
        reads = [("/summary", None, "GET summary under plan")] * 12 + \
                [("/exposures", {"limit": 500}, "GET exposures under plan")] * 12 + \
                [("/deployments/dep-%03d" % i, None, "GET deployment under plan") for i in range(12)] + \
                [("/advisories/ADV-%03d" % i, None, "GET advisory under plan") for i in range(13)]
        with cf.ThreadPoolExecutor(51) as ex:
            fp = ex.submit(post, "/plans", OPS, {"day": day, "slots": slots}, "POST plans")
            futs = [ex.submit(get, *r) for r in reads]
            p = fp.result()
            for f in futs:
                f.result()
        assert p.status_code == 201, p.text
        ups = p.json()["plan"]["upgrades"]
        assert len(ups) == min(slots, 300), (slots, len(ups))
        assert all(u["package"] == hot and u["version"] == "1.2900.0" for u in ups), ups[:3]
    par(get, [("/summary",)] * 50, 50)
    par(get, [("/exposures", {"limit": 500})] * 50, 50)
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
