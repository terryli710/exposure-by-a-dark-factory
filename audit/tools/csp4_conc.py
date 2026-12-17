"""Hard planted-solution rule-4 instance (auditor): 1 deployment, N packages, V versions each (index 0 = run version),
each release requires up to 10 other packages with random intervals, all consistent with a planted moved set that
moves package q00.  Rule 4 (slots 1000) then requires a plan upgrade of q00.  usage: csp4.py URL SEED N V WIDTH_PCT [MOVED_PCT [K requires per release, default 10]]
Prints plan time and whether q00 was upgraded."""
import sys, time, random, httpx
U = sys.argv[1]; seed = int(sys.argv[2]); N = int(sys.argv[3]); V = int(sys.argv[4]); W = int(sys.argv[5]); M = int(sys.argv[6]) if len(sys.argv) > 6 else 50; K = int(sys.argv[7]) if len(sys.argv) > 7 else 10
rng = random.Random(seed)
c = httpx.Client(base_url=U, timeout=60)
assert c.post("/_test/reset", json={"teams": [{"team_id": "t", "token": "tt"}], "deployments": [{"deployment_id": "h", "team_id": "t", "criticality": 3, "windows": list(range(7))}], "feed_token": "f", "scanner_token": "s", "ops_token": "o"}).status_code == 204
n = [0]
def post(path, body, tok):
    n[0] += 1
    r = c.post(path, json=body, headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": f"k{n[0]}"})
    assert r.status_code in (200, 201), (path, r.status_code, r.text[:200]); return r
P = [f"q{i:02d}" for i in range(N)]
s = [0] * N
for i in range(N):
    if i == 0 or rng.randrange(100) < M: s[i] = rng.randrange(1, V)
vs = lambda k: f"1.0.{k}"
for i, p in enumerate(P):
    for k in range(V):
        nb = rng.sample([j for j in range(N) if j != i], min(K, N - 1))
        reqs = []
        for j in nb:
            w = max(1, V * W // 100)
            if s[i] == k:
                lo = rng.randint(max(0, s[j] - w + 1), s[j]); 
            else:
                lo = rng.randint(0, V - w)
            hi = lo + w
            if hi >= V: reqs.append({"package": P[j], "range": {"introduced": vs(lo) if lo > 0 else None, "fixed": None}})
            else: reqs.append({"package": P[j], "range": {"introduced": vs(lo) if lo > 0 else None, "fixed": vs(hi)}})
        post("/releases", {"package": p, "version": vs(k), "day": 0, "requires": reqs}, "f")
post("/deployments/h/scans", {"day": 0, "packages": [{"package": p, "version": vs(0)} for p in P]}, "s")
post("/advisories", {"advisory_id": "A0", "package": P[0], "severity": 50, "likelihood": 10, "day": 0, "ranges": [{"introduced": None, "fixed": vs(1)}]}, "f")
import threading
lat = []; stop = threading.Event()
def loader(k):
    cc = httpx.Client(base_url=U, timeout=30); j = 0
    time.sleep(0.05)
    while not stop.is_set() and j < 30:
        j += 1; t0 = time.time()
        if j % 3 == 0: r = cc.get("/summary", headers={"Authorization": "Bearer o"})
        elif j % 3 == 1: r = cc.get("/exposures?limit=50", headers={"Authorization": "Bearer o"})
        else: r = cc.post("/deployments/h/scans", json={"day": 0, "packages": [{"package": p, "version": "1.0.0"} for p in P]}, headers={"Authorization": "Bearer s", "Idempotency-Key": "ld%d-%d" % (k, j)})
        lat.append((round(time.time() - t0, 3), r.status_code, j % 3))
ths = [threading.Thread(target=loader, args=(k,)) for k in range(50)]
[t_.start() for t_ in ths]
t = time.time(); r = post("/plans", {"day": 1, "slots": 1000}, "o"); dt = time.time() - t
stop.set(); [t_.join() for t_ in ths]
lat.sort(reverse=True); print("50 loaders: %d requests, slowest 5 (s, status, kind): %s; statuses %s" % (len(lat), lat[:5], sorted(set(x[1] for x in lat))))
ups = r.json()["plan"]["upgrades"]
print("seed %d N %d V %d W %d M %d K %d plan %.3fs upgrades %d q00 moved: %s planted-set-size %d" % (seed, N, V, W, M, K, dt, len(ups), any(u["package"] == "q00" for u in ups), sum(1 for x in s if x)), flush=True)
