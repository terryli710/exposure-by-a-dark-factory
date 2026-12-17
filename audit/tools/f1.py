"""huge days: closing scan, as_of, overdue, export/import.  usage: f1.py URL CONTAINER"""
import sys, httpx, json
h=httpx.Client(base_url=sys.argv[1],timeout=30); bad=[0]
def chk(n,c,i=''):
    if not c: bad[0]+=1; print('FAIL',n,str(i)[:300])
body={'teams':[{'team_id':'t1','token':'tk1'}],'deployments':[{'deployment_id':'d1','team_id':'t1','criticality':3,'windows':[0,1,2,3,4,5,6]}],'feed_token':'tf','scanner_token':'ts','ops_token':'to'}
def P(t,p,b,k): return h.post(p,json=b,headers={'Authorization':'Bearer '+t,'Idempotency-Key':k})
def G(p,**kw): return h.get(p,headers={'Authorization':'Bearer to'},params=kw)
for base in (2**31-3, 2**32-2, 2**53-2, 2**63-2, 2**64-2, 10**30):
    h.post('/_test/reset',json=body)
    P('tf','/releases',{'package':'p','version':'1.0.0','day':0},'1');P('tf','/releases',{'package':'p','version':'2.0.0','day':0},'2')
    P('tf','/advisories',{'advisory_id':'A','package':'p','ranges':[{'introduced':None,'fixed':'2.0.0'}],'severity':50,'likelihood':1,'day':0},'3')
    calls=[]
    def add(t,p,b,k):
        r=P(t,p,b,k); calls.append((t,p,b,k,r.status_code,r.json())); return r
    chk('scan1 %d'%base, add('ts','/deployments/d1/scans',{'day':base,'packages':[{'package':'p','version':'1.0.0'}]},'s1').status_code==200)
    r=add('ts','/deployments/d1/scans',{'day':base+3,'packages':[{'package':'p','version':'2.0.0'}]},'s2'); chk('closing scan %d'%base, r.status_code==200, r.text)
    r=add('ts','/deployments/d1/scans',{'day':base+5,'packages':[{'package':'p','version':'1.0.0'}]},'s3'); chk('reopen',r.status_code==200,r.text)
    r=add('to','/plans',{'day':base+6,'slots':0},'p1'); chk('plan',r.status_code==201,r.text)
    ex=lambda a: G('/exposures',as_of=str(a)).json()['exposures']
    chk('as_of base open', len(ex(base))==1 and ex(base)[0]['opened_day']==base, ex(base))
    chk('as_of base+3 closed', ex(base+3)==[])
    e5=ex(base+5); chk('as_of base+5 reopened', len(e5)==1 and e5[0]['opened_day']==base+5 and e5[0]['fix_by']==base+5+90, e5)
    chk('as_of base-1', ex(base-1)==[] if base>0 else True)
    s=G('/summary',as_of=str(base+5)).json(); chk('summary', s=={'day':base+5,'open_exposures':1,'overdue':0,'exploited_open':0,'risk':3*50}, s)
    P('tf','/advisories/A/exploited',{'day':base+7},'x1')
    r=G('/summary',as_of=str(base+6)).json(); chk('exploited not yet', r['exploited_open']==0 and r['risk']==150, r)
    r=G('/summary',as_of=str(base+7)).json(); chk('exploited', r['exploited_open']==1 and r['risk']==1500, r)
    P('to','/plans',{'day':base+5+91,'slots':0},'p2')
    r=G('/summary',as_of=str(base+5+91)).json(); chk('overdue', r['overdue']==1 and r['risk']==3*50*10*5, r)
    r=G('/summary',as_of=str(base+5+90)).json(); chk('not overdue at fix_by', r['overdue']==0, r)
    d=G('/deployments/d1',as_of=str(base+4)).json()['deployment']; chk('deployment as_of', d['last_scan_day']==base+3 and d['packages'][0]['version']=='2.0.0', d)
    exb=h.get('/_test/export').content
    pre={a:ex(a) for a in (base,base+3,base+5,base+96)}
    h.post('/_test/reset',json=body)
    r=h.post('/_test/import',content=exb,headers={'Content-Type':'application/json'}); chk('import',r.status_code==204,r.text)
    for a in pre: chk('as_of after import %d'%a, ex(a)==pre[a])
    chk('replays', all((lambda r:(r.status_code,r.json())==(c[4],c[5]))(P(*c[:4])) for c in calls))
    chk('export equal', h.get('/_test/export').content==exb)
    print('base',base,'done')
print('FAILS',bad[0])
