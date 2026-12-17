"""Kill the service (SIGKILL) during a stream of scans, start it again, and check
that every answered scan is remembered with the same answer (durable before the
answer) and that as_of reads of the past agree with what was answered.
    EXPOSURE_URL=http://localhost:18201 CONTAINER=builder-s3 python kill_scans.py"""
import os, subprocess, threading, time
import httpx
U = os.environ.get("EXPOSURE_URL", "http://localhost:18201")
NAME = os.environ.get("CONTAINER", "builder-s3")
c = httpx.Client(base_url=U, timeout=5)
assert c.post("/_test/reset", json={"teams": [], "deployments": [
    {"deployment_id": "d1", "team_id": "t", "criticality": 3, "windows": [0]}],
    "feed_token": "f", "scanner_token": "s", "ops_token": "o"} | {"teams": [
        {"team_id": "t", "token": "tt"}]}).status_code == 204
H = lambda tok, k=None: {"Authorization": f"Bearer {tok}", **({"Idempotency-Key": k} if k else {})}
for v in range(50):
    assert c.post("/releases", json={"package": "p", "version": f"1.0.{v}", "day": 0},
                  headers=H("f", f"r{v}")).status_code == 201
assert c.post("/advisories", json={"advisory_id": "A1", "package": "p", "severity": 90,
              "likelihood": 1, "day": 0, "ranges": [{"introduced": None, "fixed": "1.0.25"}]},
              headers=H("f", "a1")).status_code == 201
got = {}
def body(i):
    return {"day": i, "packages": [{"package": "p", "version": f"1.0.{(i * 7) % 50}"}]}
def run():
    for i in range(100000):
        try:
            r = c.post("/deployments/d1/scans", json=body(i), headers=H("s", f"s{i}"))
            got[i] = (r.status_code, r.text)
        except Exception:
            break
t = threading.Thread(target=run); t.start()
time.sleep(2.0)
subprocess.run(["docker", "kill", "-s", "KILL", NAME], check=True)
t.join()
print("answered", len(got))
subprocess.run(["docker", "start", NAME], check=True, capture_output=True)
for _ in range(120):
    try:
        if httpx.get(U + "/health").status_code == 200:
            break
    except Exception:
        time.sleep(0.5)
c = httpx.Client(base_url=U, timeout=5)
bad = 0
for i in sorted(got):
    r = c.post("/deployments/d1/scans", json=body(i), headers=H("s", f"s{i}"))
    if (r.status_code, r.text) != got[i]:
        bad += 1; print("mismatch", i, got[i], r.status_code, r.text[:200])
last = max(got)
for x in range(0, last, max(1, last // 50)):
    ex = c.get("/exposures", params={"as_of": str(x)}, headers=H("o")).json()["exposures"]
    held = (x * 7) % 50 < 25
    if [e["version"] for e in ex] != ([f"1.0.{(x * 7) % 50}"] if held else []):
        bad += 1; print("as_of", x, ex)
print("bad", bad)
