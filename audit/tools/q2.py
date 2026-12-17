import httpx
h = httpx.Client(base_url='http://localhost:18401', timeout=30); k=[0]
def P(t, path, b):
    k[0]+=1; return h.post(path, json=b, headers={'Authorization':'Bearer '+t,'Idempotency-Key':'q%d'%k[0]})
def G(path): return h.get(path, headers={'Authorization':'Bearer ops'}).json()
assert h.post('/_test/reset', json={'teams':[{'team_id':'t','token':'tt'}],'deployments':[{'deployment_id':'d1','team_id':'t','criticality':2,'windows':[0]}],'feed_token':'f','scanner_token':'s','ops_token':'ops'}).status_code==204
for v in ('1.0','1.5','2.0'): assert P('f','/releases',{'ecosystem':'heron','package':'lib','version':v,'day':0}).status_code==201
assert P('f','/releases',{'ecosystem':'heron','package':'lib','version':'1.5.0','day':0}).status_code==409
assert P('f','/advisories',{'advisory_id':'A','ecosystem':'heron','package':'lib','ranges':[{'introduced':'1.0','fixed':'2.0'}],'severity':95,'likelihood':1,'day':1}).status_code==201
def scan(day, v): return P('s','/deployments/d1/scans',{'day':day,'packages':[{'ecosystem':'heron','package':'lib','version':v}]})
assert scan(2,'1.0').status_code==200
e=G('/exposures')['exposures']; print(e); assert e[0]['opened_day']==2 and e[0]['fix_by']==9 and e[0]['version']=='1.0'
assert scan(3,'1.0.0').status_code==200
e=G('/exposures')['exposures']; print(e); assert e[0]['opened_day']==2 and e[0]['fix_by']==9 and e[0]['version']=='1.0.0'
assert G('/deployments/d1')['deployment']['packages'][0]['version']=='1.0.0'
assert P('ops','/deployments/d1/changes',{'day':4,'criticality':5}).status_code==200
assert scan(5,'1.5').status_code==200
e=G('/exposures')['exposures']; print(e); assert e[0]['opened_day']==2 and e[0]['version']=='1.5'
# overdue + respell
assert P('f','/releases',{'package':'x','version':'1.0.0','day':20}).status_code==201
e=G('/exposures')['exposures']; assert e[0]['overdue'] is True
assert scan(21,'1.5.0.0').status_code==200
e=G('/exposures')['exposures']; print(e); assert e[0]['overdue'] and e[0]['opened_day']==2 and e[0]['version']=='1.5.0.0'
print(G('/summary'))
# leave and come back same day -> new exposure
assert scan(22,'2.0').status_code==200; assert G('/exposures')['exposures']==[]
assert scan(22,'1.0').status_code==200
e=G('/exposures')['exposures']; print(e); assert e[0]['opened_day']==22 and e[0]['fix_by']==29 and not e[0]['overdue']
assert scan(23,'1.0').status_code==200 and G('/exposures')['exposures'][0]['opened_day']==22
print('Q2 OK')
