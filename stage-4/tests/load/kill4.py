"""Stage-4 durability under SIGKILL: a stream of mixed writes (scans, late scans,
amendments, flags with `since`, acceptances, withdrawals) is answered while the
service is killed from outside; after a restart every answered request, sent again
with its key, must get the same status and body, and the reads written down before
the kill must still be answered the same.
    load:  EXPOSURE_URL=... python kill4.py load OUT.json   (stops at the first failure)
    check: EXPOSURE_URL=... python kill4.py check OUT.json
Run `load`, kill the container (docker kill -s KILL), start it again, run `check`."""
import json
import os
import random
import sys

import httpx

U = os.environ.get("EXPOSURE_URL", "http://localhost:18200")
mode, out = sys.argv[1], sys.argv[2]
c = httpx.Client(base_url=U, timeout=5)


def H(tok, k):
    return {"Authorization": f"Bearer {tok}", "Idempotency-Key": k}


if mode == "load":
    deps = [{"deployment_id": f"d{i}", "team_id": "t", "criticality": 1 + i % 5,
             "windows": [0, 3]} for i in range(20)]
    assert c.post("/_test/reset", json={"teams": [{"team_id": "t", "token": "tt"}],
                                        "deployments": deps, "feed_token": "f",
                                        "scanner_token": "s", "ops_token": "o"}).status_code == 204
    for v in range(30):
        for p in ("p", "q"):
            c.post("/releases", json={"package": p, "version": f"1.0.{v}", "day": 0},
                   headers=H("f", f"r{p}{v}"))
    for a in range(10):
        c.post("/advisories", json={"advisory_id": f"A{a}", "package": "pq"[a % 2],
                                    "severity": 10 * a, "likelihood": 1, "day": 0,
                                    "ranges": [{"introduced": f"1.0.{a}", "fixed": f"1.0.{a + 12}"}]},
               headers=H("f", f"a{a}"))
    rnd = random.Random(3)
    sent = []
    day = top = 0
    try:
        for i in range(200000):
            if i % 40 == 0:
                day += 1
            kind = rnd.choices(["scan", "late", "amend", "flag", "accept", "withdraw"],
                               [60, 20, 4, 2, 10, 0])[0]
            if i == 5000:
                kind = "withdraw"
            d = f"d{rnd.randrange(20)}"
            a = "A9" if kind == "withdraw" else f"A{rnd.randrange(10)}"
            if kind in ("scan", "late"):
                path, tok = f"/deployments/{d}/scans", "s"
                body = {"day": day if kind == "scan" else max(0, day - rnd.randint(1, 14)),
                        "packages": [{"package": p, "version": f"1.0.{rnd.randrange(30)}"}
                                     for p in "pq"]}
            elif kind == "amend":
                path, tok = f"/advisories/{a}/amendments", "f"
                lo = rnd.randrange(20)
                body = {"day": day, "severity": rnd.randrange(101),
                        "ranges": [{"introduced": f"1.0.{lo}", "fixed": f"1.0.{lo + 8}"}]}
            elif kind == "flag":
                path, tok = f"/advisories/{a}/exploited", "f"
                body = {"day": day, "since": max(0, day - 5)}
            elif kind == "withdraw":
                path, tok = f"/advisories/{a}/withdrawal", "f"
                body = {"day": day}
            else:
                path, tok = "/acceptances", "o"
                body = {"deployment_id": d, "advisory_id": a, "day": day, "until": day + 9}
            key = f"k{i}"
            r = c.post(path, json=body, headers=H(tok, key))
            sent.append([path, tok, key, body, r.status_code, r.json()])
            if r.status_code in (200, 201):
                top = max(top, body["day"])
            # a read with known at the highest accepted day is not settled yet: later
            # requests with days up to it still count (stage 4 "Reading what was known")
            if i % 25 == 0 and day - 1 < top:
                q = {"as_of": str(max(0, day - 3)), "known": str(max(0, day - 1))}
                rd = c.get("/summary", params=q, headers={"Authorization": "Bearer o"})
                sent.append(["GET /summary", q, rd.status_code, rd.json()])
    except Exception as e:
        print("stopped after", len(sent), type(e).__name__)
    json.dump(sent, open(out, "w"))
else:
    sent = json.load(open(out))
    bad = 0
    for row in sent:
        if row[0] == "GET /summary":
            rd = c.get("/summary", params=row[1], headers={"Authorization": "Bearer o"})
            if (rd.status_code, rd.json()) != (row[2], row[3]):
                bad += 1
                print("read differs", row, rd.text)
            continue
        path, tok, key, body, status, resp = row
        r = c.post(path, json=body, headers=H(tok, key))
        if (r.status_code, r.json()) != (status, resp):
            bad += 1
            print("differs", key, path, status, r.status_code, resp, r.text)
    print("checked", len(sent), "mismatches", bad)
