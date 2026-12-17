import httpx, json, itertools, random
u='http://127.0.0.1:18400'
c=httpx.Client(base_url=u,timeout=10)
RB={'teams':[{'team_id':'t1','token':'T1'}],'deployments':[{'deployment_id':'d1','team_id':'t1','criticality':3,'windows':[0,1,2,3,4,5,6]}],'feed_token':'F','scanner_token':'S','ops_token':'O'}
assert c.post('/_test/reset',json=RB).status_code==204
tok={'/releases':'F','/advisories':'F','/advisories/A1/exploited':'F','/deployments/d1/scans':'S','/deployments/d1/changes':'O','/tokens':'O','/plans':'O'}
bad=[]
def req(m,p,body=None,raw=None,h=None):
    hh={'Authorization':'Bearer '+tok.get(p,'O'),'Idempotency-Key':str(random.random())}
    hh.update(h or {})
    try:
        r=c.request(m,p,content=raw if raw is not None else (json.dumps(body) if body is not None else None),headers=hh)
    except Exception as e:
        bad.append((m,p,'EXC',repr(e)[:80])); return
    if r.status_code>=500: bad.append((m,p,r.status_code,(raw or json.dumps(body))[:60] if (raw or body is not None) else ''))
big='9'*5000
vals=[None,True,0,-1,1.5,10**30,'x','',[],{}, [1], {'a':1}, big, '1.0.0','\x00','é'*100, [[[[]]]]]
raws=[b'\xff\xfe',b'{"day":'+big.encode()+b'}',b'[',b'{'*5000,b'[' *5000,b'null',b'NaN',b'{"day":Infinity}',b'',b'{"day":1e999}',b'{"day":-0}',b'{"day":1}garbage',b'{"day":1,"day":2}']
for p in tok:
    for raw in raws: req('POST',p,raw=raw)
    for k in ['day','package','version','packages','severity','likelihood','ranges','advisory_id','team_id','token','slots','criticality','windows','feed','scanner','role']:
        for v in vals:
            body={'day':5,'package':'a','version':'1.0.0','advisory_id':'A1','ranges':[{'introduced':None,'fixed':None}],'severity':5,'likelihood':5,'packages':[],'slots':1,'team_id':'t1','token':'zz','criticality':2,'windows':[1]}
            body[k]=v; req('POST',p,body)
req('POST','/_test/import',raw=b'\xff'); req('POST','/_test/import',raw=b'{"x":'+big.encode()+b'}'); req('POST','/_test/reset',raw=b'{"teams":'+b'['*3000+b'}')
req('POST','/_test/reset',{'teams':[{'team_id':1,'token':[]}],'deployments':[],'feed_token':{}, 'scanner_token':1,'ops_token':None})
for q in ['limit='+big,'limit=%ff','after=%00/%00','after='+'a'*1000,'deployment_id=%zz','limit=1&limit=2','x=%','limit=1e3','limit=٣','after=a/b/c','deployment_id=%C3%28']:
    req('GET','/exposures?'+q)
for p in ['/deployments/%ff','/deployments/'+'a'*5000,'/advisories/%00','/deployments/d1%2Fx','//','/%','/exposures/','/summary?x=%ff','/deployments/d1/scans']:
    req('GET',p)
for h in [{'Authorization':'Bearer \xe9'},{'Authorization':'Bearer '+'a'*100000},{'Idempotency-Key':'\xe9'},{'Idempotency-Key':'k'*201},{'Content-Type':'text/plain'}]:
    try: req('POST','/releases',{'package':'a','version':'1.0.0','day':1},h=h)
    except Exception as e: print('client',e)
print('5xx/exc:',bad)
