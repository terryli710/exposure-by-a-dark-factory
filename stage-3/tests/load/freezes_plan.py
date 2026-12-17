"""N1: plan time with many freezes (merged spans). 300 deployments x 30 packages,
3,000 releases, 600 advisories; FREEZES freezes on every deployment, spread over
the quarter (disjoint, so nothing merges), then plans on days in and out of them.
    EXPOSURE_URL=http://localhost:18201 FREEZES=40 python freezes_plan.py"""
import os, random, time
import httpx
U = os.environ.get("EXPOSURE_URL", "http://localhost:18201")
F = int(os.environ.get("FREEZES", "40"))
rnd = random.Random(7)
c = httpx.Client(base_url=U, timeout=30)
deps = [{"deployment_id": f"d{i:03d}", "team_id": "t", "criticality": 1 + i % 5,
         "windows": [0, 1, 2, 3, 4, 5, 6]} for i in range(300)]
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
P = [f"p{i:03d}" for i in range(100)]
for p in P:
    for k in range(30):
        post("/releases", {"package": p, "version": f"1.{k}.0", "day": 0}, "f")
for d in deps:
    post(f"/deployments/{d['deployment_id']}/scans", {"day": 0, "packages": [
        {"package": p, "version": f"1.{rnd.randrange(10)}.0"} for p in rnd.sample(P, 30)]}, "s")
for a in range(600):
    post("/advisories", {"advisory_id": f"A{a}", "package": rnd.choice(P), "severity": rnd.randrange(101),
                         "likelihood": 10, "day": 0, "ranges": [{"introduced": None,
                         "fixed": f"1.{rnd.randrange(5, 30)}.0"}]}, "f")
t = time.time()
r = post("/plans", {"day": 0, "slots": 18}, "o")
print("no freezes: plan %.3fs" % (time.time() - t), len(r.json()["plan"]["upgrades"]))
t = time.time()
for d in deps:
    for j in range(F):     # disjoint spans of one day, every other day from day 3 on
        s = 3 + 2 * j * 1000 // F if F > 90 else 3 + 2 * j
        post("/freezes", {"deployment_id": d["deployment_id"], "from": s, "until": s, "day": 1}, "o")
print("freezes", F * 300, "%.1fs" % (time.time() - t))
for day in (2, 3, 4):
    t = time.time()
    r = post("/plans", {"day": day, "slots": 18}, "o")
    print("day", day, "plan %.3fs" % (time.time() - t), len(r.json()["plan"]["upgrades"]), flush=True)
