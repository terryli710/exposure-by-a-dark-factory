"""Rule 4 on requirement data built against the search (fix request F2 on aa61f7b).

The dead-chain trap of adversarial_plan.py (300 deployments x 30 packages, 99 releases
each, every release requiring 10 other packages in a 3-version window, the last one
needing a package nobody runs, so no allowed set exists and every forced-move branch
fails late), plus a deployment at the end of the order that does have an allowed set:
  MODE=pair  d299 runs q00..q27, pa, pb; pb 1.0.0 requires pa < 1.0.1, pb 1.0.1
             requires pa >= 1.0.1; advisory P1 covers pa < 1.0.1. Expected
             {d299 pa 1.0.1, d299 pb 1.0.1}.
  MODE=three zzz runs api 1.0.0, libz 1.0.0, worker 1.0.0 next to the trap; api 2.0.0
             needs libz >= 1.1.0 and worker >= 2.0.0, libz 1.1.0 needs api >= 2.0.0,
             worker 2.0.0 needs api >= 2.0.0; advisory Z1 covers libz < 1.1.0.
             Expected {zzz api 2.0.0, libz 1.1.0, worker 2.0.0}.
VARY=1 gives every trap deployment its own versions (q at 1.0.(i % 37)), so no two
deployments share a search; VARY=2 gives
every deployment its own mix (q_j at 1.0.((i + 7j) % 50)), so no two run maps are equal. Each plan must take under 0.5 s and give the expected set
with 1000 slots and with 3 slots.
    EXPOSURE_URL=http://localhost:18201 MODE=pair VARY=1 python rule4_traps.py"""
import os
import time

import httpx

U = os.environ.get("EXPOSURE_URL", "http://localhost:18201")
MODE = os.environ.get("MODE", "pair")
VARY = os.environ.get("VARY") in ("1", "2")
VARY_ALL = os.environ.get("VARY") == "2"
c = httpx.Client(base_url=U, timeout=60)
ids = [f"d{i:03d}" for i in range(300)]
if MODE == "three":
    ids[-1] = "zzz"
deps = [{"deployment_id": d, "team_id": "t", "criticality": 1 + i % 5,
         "windows": [0, 1, 2, 3, 4, 5, 6]} for i, d in enumerate(ids)]
assert c.post("/_test/reset", json={"teams": [{"team_id": "t", "token": "tt"}],
              "deployments": deps, "feed_token": "f", "scanner_token": "s",
              "ops_token": "o"}).status_code == 204
n = [0]


def post(path, body, tok):
    n[0] += 1
    r = c.post(path, json=body, headers={"Authorization": f"Bearer {tok}",
                                         "Idempotency-Key": f"k{n[0]}"})
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r


def req(p, intro, fixed):
    return {"package": p, "range": {"introduced": intro, "fixed": fixed}}


P = [f"q{i:02d}" for i in range(30)]
for i, p in enumerate(P):
    for k in range(99):
        reqs = []
        if k > 0:
            for j in range(1, 11):
                if i == 29 and j == 1:
                    reqs.append(req("ghost", None, None))
                    continue
                reqs.append(req(P[(i + j) % 30], f"1.0.{k}", f"1.0.{k + 3}"))
        post("/releases", {"package": p, "version": f"1.0.{k}", "day": 0, "requires": reqs}, "f")
if MODE == "pair":
    post("/releases", {"package": "pa", "version": "1.0.0", "day": 0}, "f")
    post("/releases", {"package": "pa", "version": "1.0.1", "day": 0}, "f")
    post("/releases", {"package": "pb", "version": "1.0.0", "day": 0,
                       "requires": [req("pa", None, "1.0.1")]}, "f")
    post("/releases", {"package": "pb", "version": "1.0.1", "day": 0,
                       "requires": [req("pa", "1.0.1", None)]}, "f")
    late = {"pa": "1.0.0", "pb": "1.0.0"}
    expected = [("d299", "pa", "1.0.1"), ("d299", "pb", "1.0.1")]
    late_qs = P[:28]
else:
    for p, v, r in (("api", "1.0.0", []), ("libz", "1.0.0", []), ("worker", "1.0.0", []),
                    ("api", "2.0.0", [req("libz", "1.1.0", None), req("worker", "2.0.0", None)]),
                    ("libz", "1.1.0", [req("api", "2.0.0", None)]),
                    ("worker", "2.0.0", [req("api", "2.0.0", None)])):
        post("/releases", {"package": p, "version": v, "day": 0, "requires": r}, "f")
    late = {"api": "1.0.0", "libz": "1.0.0", "worker": "1.0.0"}
    expected = [("zzz", "api", "2.0.0"), ("zzz", "libz", "1.1.0"), ("zzz", "worker", "2.0.0")]
    late_qs = P[:27]
for i, d in enumerate(ids):
    if VARY_ALL:
        pk = {p: f"1.0.{(i + 7 * j) % 50}" for j, p in enumerate(late_qs if d == ids[-1] else P)}
    else:
        v = f"1.0.{i % 37}" if VARY else "1.0.0"
        pk = {p: v for p in (late_qs if d == ids[-1] else P)}
    if d == ids[-1]:
        pk.update(late)
    post(f"/deployments/{d}/scans",
         {"day": 0, "packages": [{"package": p, "version": x} for p, x in pk.items()]}, "s")
for i, p in enumerate(P):
    post("/advisories", {"advisory_id": f"A{i}", "package": p, "severity": 50 + i,
                         "likelihood": 10, "day": 0,
                         "ranges": [{"introduced": None, "fixed": "1.0.51"}]}, "f")
target = "pa" if MODE == "pair" else "libz"
post("/advisories", {"advisory_id": "Z1", "package": target, "severity": 1, "likelihood": 1,
                     "day": 0, "ranges": [{"introduced": None, "fixed": "1.0.1" if MODE == "pair"
                                           else "1.1.0"}]}, "f")
print("releases", n[0])
worst = 0
for day, slots in ((1, 1000), (2, 3), (3, 1000), (4, 3)):
    t = time.time()
    r = post("/plans", {"day": day, "slots": slots}, "o")
    took = time.time() - t
    worst = max(worst, took)
    ups = sorted((u["deployment_id"], u["package"], u["version"])
                 for u in r.json()["plan"]["upgrades"])
    print(MODE, "VARY" if VARY else "", "day", day, "slots", slots, "%.3fs" % took,
          "upgrades", ups, flush=True)
    assert ups == expected, ups
print("worst %.3fs" % worst)
