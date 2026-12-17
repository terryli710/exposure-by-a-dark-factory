"""Stage-4 full-volume timing: 20 teams, 300 deployments x 30 packages, 100 packages,
3,000 releases, 600 advisories, DAYS days. Every day a share of deployments is scanned,
a share LATE is scanned late (1 to 14 days back), and from day 10 on every 5 days an
advisory is amended, one is flagged with `since`, 10 open exposures are accepted;
one advisory is withdrawn every 30 days. Times every kind of request, then `as_of` and
`known` reads with 50 in flight, export and import.
    usage: full_volume4.py <hot|random> <days> <scan share> [late share]
    env: EXPOSURE_URL (default http://localhost:18200)
hot: every advisory is on one package of 2,901 releases (the hardest shape for runs:
each change of its version opens and closes many exposures)."""
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

U = os.environ.get("EXPOSURE_URL", "http://localhost:18200")
shape, days, share = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
late = float(sys.argv[4]) if len(sys.argv) > 4 else 0.1
rnd = random.Random(7)
c = httpx.Client(base_url=U, timeout=60)
teams = [{"team_id": f"team{i:02d}", "token": f"tk{i}"} for i in range(20)]
deps = [{"deployment_id": f"dep{i:03d}", "team_id": f"team{i % 20:02d}",
         "criticality": rnd.randint(1, 5), "windows": rnd.sample(range(7), rnd.randint(1, 3))}
        for i in range(300)]
assert c.post("/_test/reset", json={"teams": teams, "deployments": deps, "feed_token": "f",
                                     "scanner_token": "s", "ops_token": "o"}).status_code == 204
k = [0]
worst, count = {}, {}


def P(path, body, tok, cl=c, ok=(200, 201, 409)):
    k[0] += 1
    r = cl.post(path, json=body, headers={"Authorization": "Bearer " + tok,
                                          "Idempotency-Key": f"k{k[0]}-{rnd.random()}"})
    assert r.status_code in ok, (path, r.status_code, r.text)
    return r


def timed(name, f):
    t = time.time()
    r = f()
    dt = time.time() - t
    worst[name] = max(worst.get(name, 0), dt)
    count[name] = count.get(name, 0) + 1
    return r


if shape == "hot":
    pk = ["hot"] + [f"p{i:02d}" for i in range(99)]
    rels = {"hot": [(1, i // 100, i % 100) for i in range(2901)]}
    for p in pk[1:]:
        rels[p] = [(1, 0, 0)]
else:
    pk = [f"p{i:02d}" for i in range(100)]
    rels = {p: sorted({(rnd.randint(0, 3), rnd.randint(0, 9), rnd.randint(0, 20))
                       for _ in range(30)}) for p in pk}


def vs(v):
    return "%d.%d.%d" % v


t = time.time()
for p in pk:
    for v in rels[p]:
        P("/releases", {"package": p, "version": vs(v), "day": 0}, "f")
print("releases", sum(map(len, rels.values())), "%.1fs" % (time.time() - t), flush=True)


def ranges(p):
    r = rels[p]
    out = []
    for _ in range(10 if shape == "hot" else rnd.randint(1, 3)):
        i = rnd.randrange(len(r))
        j = min(len(r) - 1, i + rnd.randint(1, len(r) // 3 + 1))
        if j <= i:
            out.append({"introduced": None, "fixed": None})
        else:
            out.append({"introduced": vs(r[i]), "fixed": vs(r[j])})
    return out


adv_pkg = {}
for a in range(600):
    p = "hot" if shape == "hot" else rnd.choice(pk)
    adv_pkg[f"ADV-{a:04d}"] = p
    P("/advisories", {"advisory_id": f"ADV-{a:04d}", "package": p, "ranges": ranges(p),
                      "severity": rnd.randint(0, 100), "likelihood": rnd.randint(0, 1000),
                      "day": 0}, "f")


def rv(p):
    r = rels[p]
    return r[rnd.randrange(len(r) // 2 + 1)]


def scanbody(day):
    names = ["hot"] + rnd.sample(pk[1:], 29) if shape == "hot" else rnd.sample(pk, 30)
    return {"day": day, "packages": [{"package": p, "version": vs(rv(p))} for p in names]}


pool = ThreadPoolExecutor(8)
clients = [httpx.Client(base_url=U, timeout=60) for _ in range(8)]
H = {"Authorization": "Bearer o"}
withdrawn = set()
t = time.time()
for day in range(days):
    bodies = [(d["deployment_id"], scanbody(day)) for d in deps
              if day == 0 or rnd.random() < share]
    if day > 0:
        bodies += [(d["deployment_id"], scanbody(max(0, day - rnd.randint(1, 14))))
                   for d in deps if rnd.random() < late]
    list(pool.map(lambda x: timed("scan" if x[1][1]["day"] == day else "late scan",
                                  lambda: P(f"/deployments/{x[1][0]}/scans", x[1][1], "s",
                                            clients[x[0] % 8])), enumerate(bodies)))
    if day % 10 == 0:
        timed("flag", lambda: P("/advisories/ADV-%04d/exploited" % day,
                                {"day": day, "since": max(0, day - 7)}, "f"))
    if day >= 10 and day % 5 == 0:
        a = "ADV-%04d" % rnd.randrange(600)
        timed("amendment", lambda: P(f"/advisories/{a}/amendments",
                                     {"day": day, "ranges": ranges(adv_pkg[a]),
                                      "severity": rnd.randint(0, 100)}, "f"))
        ex = c.get("/exposures", params={"limit": 500}, headers=H).json()["exposures"]
        for e in rnd.sample(ex, min(10, len(ex))):
            timed("acceptance", lambda: P("/acceptances", {
                "deployment_id": e["deployment_id"], "advisory_id": e["advisory_id"],
                "until": day + rnd.randint(0, 30), "day": day}, "o"))
    if day % 30 == 29:
        a = "ADV-%04d" % rnd.randrange(600)
        timed("withdrawal", lambda: P(f"/advisories/{a}/withdrawal", {"day": day}, "f"))
    timed("plan", lambda: P("/plans", {"day": day, "slots": 1000 if day % 2 else 50}, "o"))
    timed("summary", lambda: c.get("/summary", headers=H))
    timed("exposures", lambda: c.get("/exposures", params={"limit": 500,
                                                           "after": "dep150/ADV-0300"}, headers=H))
    if day % 20 == 19:
        print("day", day, "%.1fs" % (time.time() - t), {n: round(v, 3) for n, v in worst.items()},
              flush=True)
print("days done %.1fs" % (time.time() - t), flush=True)
if os.environ.get("STOP"):      # leave the state for an in-process look
    sys.exit(0)
s = c.get("/summary", headers=H).json()
print(s)
top = days - 1


def past(x, kn=None):
    q = {"as_of": str(x)}
    if kn is not None:
        q["known"] = str(kn)
    tag = "" if kn is None else " known"
    timed("as_of summary" + tag, lambda: c.get("/summary", params=q, headers=H))
    timed("as_of exposures" + tag, lambda: c.get("/exposures", params=dict(q, limit=500), headers=H))


for x in list(range(0, days, max(1, days // 12))) + [top]:
    past(x)
    past(x, min(top, x + rnd.randint(0, 14)))


def flight(i):
    x = rnd.randrange(days)
    q = {"as_of": str(x)}
    if i % 2:
        q["known"] = str(min(top, x + rnd.randint(0, 20)))
    cl = clients[i % 8]
    t1 = time.time()
    r = cl.get(["/summary", "/exposures", "/deployments/dep%03d" % (i % 300)][i % 3],
               params=q, headers=H)
    assert r.status_code == 200, r.text
    return time.time() - t1


with ThreadPoolExecutor(50) as fl:
    lat = sorted(fl.map(flight, range(600)))
print("as_of/known 600 reads, 50 in flight: max %.3fs p50 %.3fs" % (lat[-1], lat[300]), flush=True)
doc = timed("export", lambda: c.get("/_test/export"))
print("export bytes", len(doc.content), flush=True)
t1 = time.time()
r = c.post("/_test/import", content=doc.content)
print("import", r.status_code, "%.2fs" % (time.time() - t1), flush=True)
print(c.get("/summary", headers=H).json() == s)
print({n: (round(v, 3), count[n]) for n, v in worst.items()})
