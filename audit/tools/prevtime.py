import httpx, random, time, sys
c=httpx.Client(base_url='http://127.0.0.1:18400',timeout=20)
H=lambda t,k=None:{'Authorization':'Bearer '+t, **({'Idempotency-Key':k} if k else {})}
deps=[{'deployment_id':'d%03d'%i,'team_id':'t%d'%(i%20),'criticality':1+i%5,'windows':[0,1,2,3,4,5,6]} for i in range(300)]
c.post('/_test/reset',json={'teams':[{'team_id':'t%d'%i,'token':'T%d'%i} for i in range(20)],'deployments':deps,'feed_token':'F','scanner_token':'S','ops_token':'O'})
n=0
def k():
    global n; n+=1; return 'k%d'%n
for p in range(100):
    for v in range(30):
        assert c.post('/releases',json={'package':'p%02d'%p,'version':'1.%d.0'%v,'day':0},headers=H('F',k())).status_code==201
mode=sys.argv[1]
for a in range(600):
    p=a%100
    # advisory holding only 0.x (never run): never holds anything released
    r=[{'introduced':'0.0.0','fixed':'0.5.0'}] if mode=='none' else [{'introduced':'1.0.0','fixed':'1.%d.0'%(1+a%3)}]
    assert c.post('/advisories',json={'advisory_id':'A%d'%a,'package':'p%02d'%p,'ranges':r,'severity':50,'likelihood':5,'day':0},headers=H('F',k())).status_code==201
for i in range(300):
    pk=[{'package':'p%02d'%((i*7+j)%100),'version':'1.0.0'} for j in range(30)]
    assert c.post('/deployments/d%03d/scans'%i,json={'day':1,'packages':pk},headers=H('S',k())).status_code==200
for d in range(2,6):
    t=time.time(); r=c.post('/plans',json={'day':d,'slots':1000},headers=H('O',k())); dt=time.time()-t
    u=r.json()['plan']['upgrades']
    print(mode,d,r.status_code,len(u),'%.3fs'%dt)
    # carry out: scan upgrades
    byd={}
    for x in u: byd.setdefault(x['deployment_id'],{})[x['package']]=x['version']
    for dep,m in byd.items():
        cur=c.get('/deployments/'+dep,headers=H('O')).json()['deployment']['packages']
        pk=[{'package':q['package'],'version':m.get(q['package'],q['version'])} for q in cur]
        c.post('/deployments/%s/scans'%dep,json={'day':d,'packages':pk},headers=H('S',k()))
