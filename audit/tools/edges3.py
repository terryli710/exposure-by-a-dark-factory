"""Plans with shared slots, yanks and freezes (auditor, stage 2).  usage: python edges3.py URL"""
import sys, httpx
url = sys.argv[1]
c = httpx.Client(base_url=url, timeout=20)
bad = 0
def fail(*a):
    global bad; bad += 1; print('FAIL', *[str(x)[:300] for x in a])
deps = [{'deployment_id': 'd%d' % i, 'team_id': 't1', 'criticality': 3, 'windows': list(range(7))} for i in range(1, 7)]
RESET = {'teams': [{'team_id': 't1', 'token': 'tt1'}], 'deployments': deps, 'feed_token': 'tfeed', 'scanner_token': 'tscan', 'ops_token': 'tops'}
n = [0]
def post(path, body, tok):
    n[0] += 1
    r = c.post(path, json=body, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': 'g%d' % n[0]})
    return r.status_code, r.json()
def setup():
    assert c.post('/_test/reset', json=RESET).status_code == 204
    n[0] = 0
def rel(e, p, v, day=0): return post('/releases', {'ecosystem': e, 'package': p, 'version': v, 'day': day}, 'tfeed')
def adv(i, e, p, fixed, day=0, sev=50): return post('/advisories', {'advisory_id': i, 'ecosystem': e, 'package': p, 'ranges': [{'introduced': None, 'fixed': fixed}], 'severity': sev, 'likelihood': 1, 'day': day}, 'tfeed')
def scan(d, pk, day=0): return post('/deployments/%s/scans' % d, {'day': day, 'packages': [{'ecosystem': e, 'package': p, 'version': v} for e, p, v in pk]}, 'tscan')
def plan(day, slots):
    st, j = post('/plans', {'day': day, 'slots': slots}, 'tops')
    if st != 201: fail('plan', day, slots, st, j); return []
    return j['plan']['upgrades']
def ups(u): return sorted((x['deployment_id'], x['ecosystem'], x['package'], x['version']) for x in u)
# T4a: shared slot, 3 deployments same heron package -> all 3 with slots 1
setup()
for v in ('1.0', '2.0', '2.1'): rel('heron', 'libz', v)
adv('A1', 'heron', 'libz', '2.0')
for d in ('d1', 'd2', 'd3'): scan(d, [('heron', 'libz', '1.0')])
u = plan(1, 1)
if len(u) != 3 or {x['version'] for x in u} - {'2.0', '2.1'} or len({x['version'] for x in u}) != 1:
    fail('shared slot: expected 3 upgrades on one version', u)
# T4b: plain takes own slots
setup()
for v in ('1.0.0', '2.0.0'): rel('plain', 'libz', v)
adv('A1', 'plain', 'libz', '2.0.0')
for d in ('d1', 'd2', 'd3'): scan(d, [('plain', 'libz', '1.0.0')])
u = plan(1, 2)
if len(u) != 2: fail('plain: slots 2 -> 2 upgrades', u)
# T4c: two heron versions needed (different ranges), slots 1: exactly one class used
setup()
for v in ('1.0', '2.0', '3.0'): rel('heron', 'libz', v)
adv('A1', 'heron', 'libz', '2.0'); 
scan('d1', [('heron', 'libz', '1.0')])
for v in ('1.0',): scan('d2', [('heron', 'libz', v)])
# d3: runs 2.0 with advisory fixed=3.0 -> needs 3.0
adv('A2', 'heron', 'libz', '3.0', sev=10)
scan('d3', [('heron', 'libz', '2.0')])
u = plan(1, 1)
cls = {(x['ecosystem'], x['package'], x['version']) for x in u}
print('T4c upgrades', ups(u))
if len(cls) > 1: fail('slots exceeded', u)
# crane/heron/wren spellings share a slot: 2.0 and 2.0.0 are one version
setup()
rel('heron', 'libz', '1.0'); rel('heron', 'libz', '2.0')
adv('A1', 'heron', 'libz', '2.0')
for d in ('d1', 'd2'): scan(d, [('heron', 'libz', '1.0')])
rel('crane', 'libz', '1.0'); rel('crane', 'libz', '2.0'); adv('A2', 'crane', 'libz', '2.0')
scan('d3', [('crane', 'libz', '1.0')])
u = plan(1, 1)
if len(u) not in (1, 2):  # one class: 2 heron (shared) or 1 crane
    fail('two ecosystems one slot', u)
u2 = plan(2, 2)
print('T4d slots 1 ->', ups(u), 'slots 2 ->', ups(u2))
# yank: only closing release yanked -> exposure stays, plan empty
setup()
rel('wren', 'libz', '1.0.0'); rel('wren', 'libz', '2.0.0')
adv('A1', 'wren', 'libz', '2.0.0')
scan('d1', [('wren', 'libz', '1.0.0')])
st, j = post('/yanks', {'ecosystem': 'wren', 'package': 'libz', 'version': '2.0.0+zz', 'day': 1}, 'tfeed')
if st != 200 or j['yank']['version'] != '2.0.0': fail('yank by build text', st, j)
if plan(1, 5): fail('plan used a yanked release')
rel('wren', 'libz', '2.0.1', 2)
u = plan(2, 5)
if ups(u) != [('d1', 'wren', 'libz', '2.0.1')]: fail('plan after a newer release', u)
st, j = scan('d1', [('wren', 'libz', '2.0.0')], 2)
if st != 200: fail('scan of a yanked release', st, j)
st, j = rel('wren', 'libz', '2.0.0+other', 3)
if st != 409: fail('release of a yanked version again', st, j)
# freeze: plan on from-1, from, until, until+1
setup()
rel('plain', 'libz', '1.0.0'); rel('plain', 'libz', '2.0.0'); adv('A1', 'plain', 'libz', '2.0.0')
scan('d1', [('plain', 'libz', '1.0.0')]); scan('d2', [('plain', 'libz', '1.0.0')])
st, j = post('/freezes', {'deployment_id': 'd1', 'from': 12, 'until': 15, 'day': 10}, 'tops')
if st != 201 or j != {'freeze': {'deployment_id': 'd1', 'from': 12, 'until': 15, 'day': 10}}: fail('freeze answer', st, j)
res = {}
for day in (11, 12, 15, 16):
    res[day] = {x['deployment_id'] for x in plan(day, 5)}
    scan('d1', [('plain', 'libz', '1.0.0')], day); scan('d2', [('plain', 'libz', '1.0.0')], day)
if 'd1' not in res[11] or 'd1' in res[12] or 'd1' in res[15] or 'd1' not in res[16] or 'd2' not in res[12]:
    fail('freeze days', res)
# freeze after plan of that day does not change the stored plan
st, j = post('/freezes', {'deployment_id': 'd2', 'from': 16, 'until': 20, 'day': 16}, 'tops')
if st != 201: fail('freeze from==day', st, j)
# plan for a frozen day: rule 4 satisfied by exempting frozen deployments only (plan with 0 upgrades OK)
u = plan(17, 5)
if any(x['deployment_id'] == 'd2' for x in u): fail('frozen d2 upgraded on 17', u)
print('edges3 done, failures:', bad)
sys.exit(1 if bad else 0)
