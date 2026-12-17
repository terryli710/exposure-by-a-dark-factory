"""Full-volume timing. usage: full_volume.py <hot|random> <days> <scan share>
env: EXPOSURE_URL (default http://localhost:18200), CONTAINER (default builder-s2),
ECO=crane makes every package crane with long versions near the 64-character limit."""
import httpx, time, random, sys, json, subprocess, os
from concurrent.futures import ThreadPoolExecutor
U=os.environ.get("EXPOSURE_URL","http://localhost:18200"); CT=os.environ.get("CONTAINER","builder-s3"); ECO=os.environ.get("ECO","plain"); shape=sys.argv[1]; days=int(sys.argv[2])
rnd=random.Random(7)
c=httpx.Client(base_url=U, timeout=30)
teams=[{"team_id":f"team{i:02d}","token":f"tk{i}"} for i in range(20)]
deps=[{"deployment_id":f"dep{i:03d}","team_id":f"team{i%20:02d}","criticality":rnd.randint(1,5),"windows":rnd.sample(range(7),rnd.randint(1,3))} for i in range(300)]
assert c.post("/_test/reset", json={"teams":teams,"deployments":deps,"feed_token":"f","scanner_token":"s","ops_token":"o"}).status_code==204
k=[0]
def P(path, body, tok, cl=c):
    k[0]+=1
    r=cl.post(path, json=body, headers={"Authorization":"Bearer "+tok,"Idempotency-Key":f"k{k[0]}-{rnd.random()}"})
    assert r.status_code in (200,201,409), (path, r.status_code, r.text)
    return r
if shape=="hot":
    pk=["hot"]+[f"p{i:02d}" for i in range(99)]
    rels={"hot":[(1,i//100,i%100) for i in range(2901)]}
    for p in pk[1:]: rels[p]=[(1,0,0)]
else:
    pk=[f"p{i:02d}" for i in range(100)]
    rels={p:sorted({(rnd.randint(0,3),rnd.randint(0,9),rnd.randint(0,20)) for _ in range(30)}) for p in pk}
vs=(lambda v:"%d.%d.%d"%v) if ECO=="plain" else (lambda v:"9:%d.%d.%d+dfsg.00001.a.b.c.d.e.f~rc.11.22-1.2.3.4.5.6.7.8"%v)
t=time.time()
for p in pk:
    for v in rels[p]: P("/releases",{"ecosystem":ECO,"package":p,"version":vs(v),"day":0},"f")
print("releases", sum(map(len,rels.values())), "%.1fs"%(time.time()-t))
def rv(p): 
    r=rels[p]; return r[rnd.randrange(len(r)//2+1)]
for a in range(600):
    p = "hot" if shape=="hot" else rnd.choice(pk)
    r=rels[p]; rg=[]
    for _ in range(10 if shape=="hot" else rnd.randint(1,3)):
        i=rnd.randrange(len(r)); j=min(len(r)-1,i+rnd.randint(1,len(r)//3+1))
        if j<=i: rg.append({"introduced":None,"fixed":None}); continue
        rg.append({"introduced":vs(r[i]),"fixed":vs(r[j])})
    P("/advisories",{"advisory_id":f"ADV-{a:04d}","ecosystem":ECO,"package":p,"ranges":rg,"severity":rnd.randint(0,100),"likelihood":rnd.randint(0,1000),"day":0},"f")
def scanbody(day):
    return {"day":day,"packages":[{"ecosystem":ECO,"package":p,"version":vs(rv(p))} for p in (["hot"]+rnd.sample(pk[1:],29) if shape=="hot" else rnd.sample(pk,30))]}
pool=ThreadPoolExecutor(8)
clients=[httpx.Client(base_url=U,timeout=30) for _ in range(8)]
worst={}
def timed(name, f):
    t=time.time(); r=f(); dt=time.time()-t; worst[name]=max(worst.get(name,0),dt); return r
t=time.time()
for day in range(days):
    bodies=[(d["deployment_id"],scanbody(day)) for d in deps if day==0 or rnd.random()<float(sys.argv[3])]
    list(pool.map(lambda x: timed("scan", lambda: P(f"/deployments/{x[1][0]}/scans", x[1][1], "s", clients[x[0]%8])), enumerate(bodies)))
    if day%10==0:
        P("/advisories/ADV-%04d/exploited"%day,{"day":day},"f")
    timed("plan", lambda: P("/plans",{"day":day,"slots":1000 if day%2 else 50},"o"))
    timed("summary", lambda: c.get("/summary",headers={"Authorization":"Bearer o"}))
    timed("exposures", lambda: c.get("/exposures",params={"limit":500,"after":"dep150/ADV-0300"},headers={"Authorization":"Bearer o"}))
print("days done %.1fs"%(time.time()-t))
s=c.get("/summary",headers={"Authorization":"Bearer o"}).json(); print(s)
doc=timed("export", lambda: c.get("/_test/export")); print("export bytes", len(doc.content))
def mem():
    return subprocess.run(["docker","stats","--no-stream","--format","{{.MemUsage}}",CT],capture_output=True,text=True).stdout.strip()
for i in range(int(os.environ.get("IMPORTS","1"))):
    t1=time.time(); r=c.post("/_test/import", content=doc.content); dt=time.time()-t1
    worst["import"]=max(worst.get("import",0),dt)
    print("import", i+1, r.status_code, "%.2fs"%dt, mem(), flush=True)
H={"Authorization":"Bearer o"}
def past(x):
    timed("as_of summary", lambda: c.get("/summary",params={"as_of":str(x)},headers=H))
    timed("as_of exposures", lambda: c.get("/exposures",params={"as_of":str(x),"limit":500},headers=H))
    timed("as_of deployment", lambda: c.get("/deployments/dep007",params={"as_of":str(x)},headers=H))
for x in list(range(0,days,max(1,days//12)))+[days-1]: past(x)
def flight(i):
    x=rnd.randrange(days); cl=clients[i%8]
    t1=time.time(); cl.get(["/summary","/exposures","/deployments/dep%03d"%(i%300)][i%3],params={"as_of":str(x)},headers=H); return time.time()-t1
with ThreadPoolExecutor(50) as fl: lat=sorted(fl.map(flight, range(500)))
print("as_of 500 reads, 50 in flight: max %.3fs p50 %.3fs"%(lat[-1],lat[250]))
print({k:round(v,3) for k,v in worst.items()})
print(mem())
t=time.time(); subprocess.run(["docker","restart","-t","0",CT],capture_output=True)
while True:
    try:
        if httpx.get(U+"/health").status_code==200: break
    except Exception: time.sleep(0.2)
print("restart to healthy %.1fs"%(time.time()-t))
print(c.get("/summary",headers={"Authorization":"Bearer o"}).json()==s)
