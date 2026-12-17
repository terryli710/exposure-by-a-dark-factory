"""Plan time when deployments carry many freezes (built against `_next_gap`, which scans every
freeze of a deployment for each day it walks). A measuring tool, not the sealed suite.
  freeze2.py URL N   300 deployments, windows [0], 30 plain packages each with an open exposure;
                     a one-day freeze on every window day 7..203 (28 per deployment) plus N far-future
                     freezes per deployment; then POST /plans day 0 with 50 and 1000 slots, timed."""
import concurrent.futures as cf
import json
import random
import sys
import time

import httpx

OPS, FEED, SCAN = "opsk1", "feedk1", "scank1"


def main(url, n):
    rng = random.Random(1)
    c = httpx.Client(base_url=url, timeout=30, limits=httpx.Limits(max_connections=16))
    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(20)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % 20), "criticality": 3,
             "windows": [0]} for i in range(300)]
    assert c.post("/_test/reset", json={"teams": teams, "deployments": deps, "feed_token": FEED,
                                        "scanner_token": SCAN, "ops_token": OPS}).status_code == 204

    def post(path, tok, body):
        r = c.post(path, json=body, headers={"Authorization": "Bearer " + tok,
                                             "Idempotency-Key": "k%x" % rng.getrandbits(48)})
        assert r.status_code in (200, 201), (path, r.status_code, r.text[:200])

    ex = cf.ThreadPoolExecutor(16)
    pk = ["p%02d" % i for i in range(30)]
    list(ex.map(lambda a: post(*a), [("/releases", FEED, {"package": p, "version": v, "day": 0})
                                    for p in pk for v in ("1.0.0", "2.0.0")]))
    list(ex.map(lambda a: post(*a), [("/advisories", FEED, {"advisory_id": "A-" + p, "package": p,
                                      "ranges": [{"introduced": None, "fixed": "2.0.0"}], "severity": 50,
                                      "likelihood": 1, "day": 0}) for p in pk]))
    list(ex.map(lambda a: post(*a), [("/deployments/%s/scans" % d["deployment_id"], SCAN,
                                      {"day": 0, "packages": [{"package": p, "version": "1.0.0"} for p in pk]})
                                     for d in deps]))
    fr = []
    for d in deps:
        for k in range(1, 30):
            fr.append(("/freezes", OPS, {"deployment_id": d["deployment_id"], "from": 7 * k, "until": 7 * k, "day": 0}))
        for j in range(n):
            fr.append(("/freezes", OPS, {"deployment_id": d["deployment_id"], "from": 10 ** 6 + j,
                                         "until": 10 ** 6 + j, "day": 0}))
    t0 = time.perf_counter()
    list(ex.map(lambda a: post(*a), fr))
    print(json.dumps({"freezes": len(fr), "post_s": round(time.perf_counter() - t0, 1)}), flush=True)
    for day, slots in ((0, 50), (1, 1000)):
        if day == 1:      # day 1 is out of window [0]: plan day 7 instead is frozen; use day 0 only
            break
        t0 = time.perf_counter()
        r = c.post("/plans", json={"day": day, "slots": slots},
                   headers={"Authorization": "Bearer " + OPS, "Idempotency-Key": "pl%d" % slots})
        dt = time.perf_counter() - t0
        print(json.dumps({"n_extra": n, "plan_day": day, "slots": slots, "status": r.status_code,
                          "upgrades": len(r.json()["plan"]["upgrades"]) if r.status_code == 201 else r.text[:100],
                          "plan_s": round(dt, 3)}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
