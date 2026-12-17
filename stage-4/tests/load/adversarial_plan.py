"""Plan time on requirement data built against the rule-3 search, at full size:
300 deployments x 30 packages, 100 releases each (3,000), every release requiring 10
other packages in a 3-version window, so moving one package forces moves of the next
ones in turn. MODE=dead: the last package's new releases need a package nobody runs,
so no allowed set exists and every branch fails late. MODE=live: they do not.
MODE=mixed: dead, and the last deployment also runs `solo`, whose exposure (lowest
severity) one upgrade without requirements closes; rule 4 needs it on every plan.
    EXPOSURE_URL=http://localhost:18201 MODE=dead python adversarial_plan.py"""
import os, time
import httpx
U = os.environ.get("EXPOSURE_URL", "http://localhost:18201")
MODE = os.environ.get("MODE", "dead")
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
P = [f"q{i:02d}" for i in range(30)]
for i, p in enumerate(P):
    for k in range(100):
        reqs = []
        if k > 0:
            for j in range(1, 11):
                if i == 29 and MODE in ("dead", "mixed") and j == 1:
                    reqs.append({"package": "ghost", "range": {"introduced": None, "fixed": None}})
                    continue
                q = P[(i + j) % 30]
                reqs.append({"package": q, "range": {"introduced": f"1.0.{k}",
                                                     "fixed": f"1.0.{k + 3}"}})
        post("/releases", {"package": p, "version": f"1.0.{k}", "day": 0, "requires": reqs}, "f")
if MODE == "mixed":
    for v in ("1.0.0", "1.0.1"):
        post("/releases", {"package": "solo", "version": v, "day": 0}, "f")
for d in deps:
    extra = ["solo"] if MODE == "mixed" and d is deps[-1] else []
    post(f"/deployments/{d['deployment_id']}/scans",
         {"day": 0, "packages": [{"package": p, "version": "1.0.0"} for p in P + extra]}, "s")
if MODE == "mixed":
    post("/advisories", {"advisory_id": "S1", "package": "solo", "severity": 1, "likelihood": 1,
                         "day": 0, "ranges": [{"introduced": None, "fixed": "1.0.1"}]}, "f")
for i, p in enumerate(P):
    post("/advisories", {"advisory_id": f"A{i}", "package": p, "severity": 50 + i,
                         "likelihood": 10, "day": 0,
                         "ranges": [{"introduced": None, "fixed": "1.0.51"}]}, "f")
for day, slots in ((1, 1000), (2, 18), (3, 1)):
    t = time.time()
    r = post("/plans", {"day": day, "slots": slots}, "o")
    ups = r.json()["plan"]["upgrades"]
    print(MODE, "plan day", day, "slots", slots, "%.3fs" % (time.time() - t),
          "upgrades", len(ups), flush=True)
    if MODE == "mixed":
        assert [u["package"] for u in ups] == ["solo"], ups
        break
