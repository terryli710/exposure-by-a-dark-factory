"""Memory after each of ten full replacements of the data in one running service (step 6).

usage: memloop.py --url URL --container NAME [--cycles 10] [--mode quarter|built] [--budget 1500]

quarter: each cycle plays a fresh largest() quarter (reset, 180 days at full volume) through the
         simulator and audits it.
built:   each cycle resets and fills the hardest shape inside §2 (300 deployments x 30 packages,
         3,000 releases, 600 advisories with 10 ranges, 180,000 open exposures), then 180 days of
         20 rescans and one plan (36/12 slots) a day.
After each cycle: `docker stats` memory of the container. Stops at --budget seconds in total."""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import secrets
import subprocess
import time

import httpx

from offline import world

FEED, SCAN, OPS = "feedtok1", "scantok1", "opstok1"


def mem(container):
    """The container's memory use as docker reports it."""
    out = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", container],
                         capture_output=True, text=True, timeout=30, check=False)
    return out.stdout.strip()


def built_cycle(url, cycle):
    """One fill of the hardest shape plus 180 days of light activity."""
    c = httpx.Client(base_url=url, timeout=20, limits=httpx.Limits(max_connections=20))
    n = [0]

    def post(path, tok, body):
        n[0] += 1
        r = c.post(path, json=body, headers={"Authorization": "Bearer " + tok,
                                              "Idempotency-Key": f"m{cycle}-{n[0]}"})
        return r.status_code

    def par(items):
        with cf.ThreadPoolExecutor(16) as ex:
            return list(ex.map(lambda it: post(*it), items))

    teams = [{"team_id": "team-%02d" % i, "token": "tt%02d" % i} for i in range(20)]
    deps = [{"deployment_id": "dep-%03d" % i, "team_id": "team-%02d" % (i % 20),
             "criticality": 5, "windows": list(range(7))} for i in range(300)]
    r = c.post("/_test/reset", json={"teams": teams, "deployments": deps, "feed_token": FEED,
                                     "scanner_token": SCAN, "ops_token": OPS})
    assert r.status_code == 204, r.text
    pkgs = ["pkg-%02d" % i for i in range(100)]
    vers = ["1.%d.0" % i for i in range(30)]
    assert set(par([("/releases", FEED, {"package": p, "version": v, "day": 0})
                    for p in pkgs for v in vers])) == {201}
    runs = {p: "1.0.0" for p in pkgs[:30]}
    assert set(par([(f"/deployments/{d['deployment_id']}/scans", SCAN,
                     {"day": 0, "packages": [{"package": p, "version": v} for p, v in runs.items()]})
                    for d in deps])) == {200}
    items = []
    for k in range(600):
        hole = 28 - (k // 20) % 10
        rg = [{"introduced": "1.%d.0" % a, "fixed": "1.%d.0" % min(a + 3, hi)}
              for lo, hi in ((0, hole), (hole + 1, 29)) for a in range(lo, hi, 3)]
        items.append(("/advisories", FEED, {"advisory_id": "ADV-%03d" % k, "package": pkgs[k % 20],
                                             "ranges": rg, "severity": 100, "likelihood": 500,
                                             "day": 0}))
    assert set(par(items)) == {201}
    slowest = 0.0
    for day in range(1, 180):
        rescans = []
        for j in range(20):
            d = deps[(day * 20 + j) % 300]["deployment_id"]
            v = "1.%d.0" % ((day + j) % 29)
            rescans.append((f"/deployments/{d}/scans", SCAN, {"day": day, "packages": [
                {"package": p, "version": v if i < 5 else "1.0.0"} for i, p in enumerate(runs)]}))
        assert set(par(rescans)) == {200}
        t0 = time.monotonic()
        assert post("/plans", OPS, {"day": day, "slots": 36 if day % 7 < 5 else 12}) == 201
        slowest = max(slowest, time.monotonic() - t0)
    c.close()
    return {"requests": n[0], "slowest_plan_s": round(slowest, 3)}


def quarter_cycle(url, cycle):  # pylint: disable=unused-argument
    """One largest() quarter played and audited."""
    seed = secrets.randbelow(10 ** 9)
    service = world.Http(url)
    try:
        w = world.World(world.make_quarter(seed, **world.largest()), service, 1)
        w.play()
        world.audit(w)
        out = {"seed": seed, "loss": w.result.loss}
    except Exception as error:  # pylint: disable=broad-exception-caught
        out = {"seed": seed, "broke": f"{type(error).__name__}: {error}"[:300]}
    out.update(calls=service.calls, slowest_s=round(service.slowest, 3))
    service.close()
    return out


def main():
    """Run the cycles."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--container", required=True)
    ap.add_argument("--cycles", type=int, default=10)
    ap.add_argument("--mode", default="quarter")
    ap.add_argument("--budget", type=float, default=1500)
    args = ap.parse_args()
    start = time.monotonic()
    print(json.dumps({"cycle": 0, "mem": mem(args.container)}), flush=True)
    for cycle in range(1, args.cycles + 1):
        if time.monotonic() - start > args.budget:
            print(json.dumps({"stopped": "budget", "after": cycle - 1}), flush=True)
            break
        t0 = time.monotonic()
        out = (built_cycle if args.mode == "built" else quarter_cycle)(args.url, cycle)
        out.update(cycle=cycle, secs=round(time.monotonic() - t0, 1), mem=mem(args.container))
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
