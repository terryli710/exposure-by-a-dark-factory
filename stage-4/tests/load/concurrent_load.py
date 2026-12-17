import httpx, threading, time, random
U="http://localhost:18200"
lat=[]; errs=[0]
def worker(n):
    c=httpx.Client(base_url=U,timeout=10); r=random.Random(n)
    for i in range(60):
        t=time.time()
        try:
            if i%3==0:
                x=c.post(f"/deployments/dep{r.randrange(300):03d}/scans",json={"day":179,"packages":[{"package":"hot","version":"1.%d.%d"%(r.randrange(29),r.randrange(100))}]},headers={"Authorization":"Bearer s","Idempotency-Key":f"c{n}-{i}"})
            elif i%3==1:
                x=c.get("/summary",headers={"Authorization":"Bearer o"})
            else:
                x=c.get("/exposures",params={"limit":500},headers={"Authorization":"Bearer o"})
            if x.status_code>=500: errs[0]+=1
        except Exception as e: errs[0]+=1
        lat.append(time.time()-t)
ts=[threading.Thread(target=worker,args=(n,)) for n in range(50)]
t=time.time(); [x.start() for x in ts]; [x.join() for x in ts]
lat.sort(); print("n",len(lat),"errs",errs[0],"p50 %.3f p99 %.3f max %.3f"%(lat[len(lat)//2],lat[int(len(lat)*.99)],lat[-1]),"total %.1fs"%(time.time()-t))
