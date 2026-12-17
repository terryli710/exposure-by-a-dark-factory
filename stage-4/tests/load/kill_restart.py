import httpx, threading, time, subprocess, sys
U="http://localhost:18200"
c=httpx.Client(base_url=U, timeout=5)
assert c.post("/_test/reset", json={"teams":[],"deployments":[],"feed_token":"f","scanner_token":"s","ops_token":"o"}).status_code==204
got={}
def run():
    for i in range(100000):
        try:
            r=c.post("/releases", json={"package":"p","version":f"1.0.{i}","day":i}, headers={"Authorization":"Bearer f","Idempotency-Key":f"k{i}"})
            got[i]=(r.status_code, r.text)
        except Exception:
            break
t=threading.Thread(target=run); t.start()
time.sleep(1.5)
subprocess.run(["docker","kill","-s","KILL","builder-s1"],check=True)
t.join()
print("answered", len(got))
subprocess.run(["docker","start","builder-s1"],check=True)
for _ in range(60):
    try:
        if httpx.get(U+"/health").status_code==200: break
    except Exception: time.sleep(0.5)
c=httpx.Client(base_url=U, timeout=5)
bad=0
n=len(got)
for i in range(n+3):
    r=c.post("/releases", json={"package":"p","version":f"1.0.{i}","day":i}, headers={"Authorization":"Bearer f","Idempotency-Key":f"k{i}"})
    if i in got and (r.status_code, r.text)!=got[i]: bad+=1; print("mismatch", i, got[i], r.status_code, r.text)
    if i not in got and r.status_code!=201: bad+=1; print("lost?", i, r.status_code, r.text)
print("bad", bad)
