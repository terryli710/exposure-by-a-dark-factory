"""Rule-4 gap probe: builder's dead-chain traps (300 deployments x 30 packages, adversarial) plus one
late deployment 'zzz' whose only closable exposure needs the spec's 3-upgrade set (libz 1.1.0 + api 2.0.0 +
worker 2.0.0).  With 1000 slots, rule 4 requires that set on the plan.  usage: trap3.py URL [ndeps [npk]]
Reports the plan time and whether the zzz upgrades are on the plan."""
import sys, time, httpx
U = sys.argv[1]; ND = int(sys.argv[2]) if len(sys.argv) > 2 else 300; NP = int(sys.argv[3]) if len(sys.argv) > 3 else 30
c = httpx.Client(base_url=U, timeout=30)
deps = [{"deployment_id": f"d{i:03d}", "team_id": "t", "criticality": 1 + i % 5, "windows": [0, 1, 2, 3, 4, 5, 6]} for i in range(ND)]
deps.append({"deployment_id": "zzz", "team_id": "t", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]})
assert c.post("/_test/reset", json={"teams": [{"team_id": "t", "token": "tt"}], "deployments": deps, "feed_token": "f", "scanner_token": "s", "ops_token": "o"}).status_code == 204
n = [0]
def post(path, body, tok):
    n[0] += 1
    r = c.post(path, json=body, headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": f"k{n[0]}"})
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r
P = [f"q{i:02d}" for i in range(NP)]
for i, p in enumerate(P):
    for k in range(100):
        reqs = []
        if k > 0:
            for j in range(1, min(11, NP)):
                if i == NP - 1 and j == 1:
                    reqs.append({"package": "ghost", "range": {"introduced": None, "fixed": None}}); continue
                reqs.append({"package": P[(i + j) % NP], "range": {"introduced": f"1.0.{k}", "fixed": f"1.0.{k + 3}"}})
        post("/releases", {"package": p, "version": f"1.0.{k}", "day": 0, "requires": reqs}, "f")
rg = lambda a, b: {"introduced": a, "fixed": b}
for v in ("1.0.0", "1.1.0", "2.0.0"): post("/releases", {"package": "libz", "version": v, "day": 0}, "f")
post("/releases", {"package": "api", "version": "1.0.0", "day": 0, "requires": [{"package": "libz", "range": rg(None, "1.1.0")}]}, "f")
post("/releases", {"package": "worker", "version": "1.0.0", "day": 0, "requires": [{"package": "libz", "range": rg(None, "1.1.0")}]}, "f")
post("/releases", {"package": "api", "version": "2.0.0", "day": 0, "requires": [{"package": "libz", "range": rg("1.1.0", None)}]}, "f")
post("/releases", {"package": "worker", "version": "2.0.0", "day": 0, "requires": [{"package": "libz", "range": rg("1.1.0", "2.0.0")}]}, "f")
for d in deps:
    if d["deployment_id"] == "zzz":
        post("/deployments/zzz/scans", {"day": 0, "packages": [{"package": p, "version": "1.0.0"} for p in ("libz", "api", "worker")]}, "s")
    else:
        post(f"/deployments/{d['deployment_id']}/scans", {"day": 0, "packages": [{"package": p, "version": "1.0.0"} for p in P]}, "s")
post("/advisories", {"advisory_id": "Z1", "package": "libz", "severity": 1, "likelihood": 1, "day": 0, "ranges": [rg(None, "1.1.0")]}, "f")
for i, p in enumerate(P):
    post("/advisories", {"advisory_id": f"A{i}", "package": p, "severity": 50 + i, "likelihood": 10, "day": 0, "ranges": [rg(None, "1.0.51")]}, "f")
for day, slots in ((1, 1000), (2, 1000), (3, 1000)):
    t = time.time()
    r = post("/plans", {"day": day, "slots": slots}, "o")
    dt = time.time() - t
    ups = r.json()["plan"]["upgrades"]
    z = sorted((u["package"], u["version"]) for u in ups if u["deployment_id"] == "zzz")
    print("plan day", day, "slots", slots, "%.3fs" % dt, "upgrades", len(ups), "zzz:", z, flush=True)
    if z: break
