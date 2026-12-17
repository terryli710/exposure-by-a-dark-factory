"""spec worked example (libz/api/worker) for each ecosystem and slot counts, plus requirement sentence edges.  usage: ex3.py URL"""
import sys, httpx, json
cl = httpx.Client(base_url=sys.argv[1], timeout=20)
n = [0]
def P(path, body, tok, key=None):
    n[0] += 1
    return cl.post(path, json=body, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key or 'e%d' % n[0]})
def G(path, tok='to', params=None):
    return cl.get(path, headers={'Authorization': 'Bearer ' + tok}, params=params)
bad = 0
def chk(name, cond, info=''):
    global bad
    if not cond:
        bad += 1; print('FAIL', name, info)
    else:
        print('ok  ', name)
def setup(eco, windows=(0,1,2,3,4,5,6)):
    cl.post('/_test/reset', json={'teams': [{'team_id': 't1', 'token': 'tt1'}], 'deployments': [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': list(windows)}],
            'feed_token': 'tf', 'scanner_token': 'ts', 'ops_token': 'to'})
    e = {'ecosystem': eco}
    rg = lambda a, b: {'introduced': a, 'fixed': b}
    ver = {'plain': ['1.0.0', '1.1.0', '2.0.0'], 'wren': ['1.0.0', '1.1.0', '2.0.0'], 'heron': ['1.0', '1.1', '2.0'], 'crane': ['1.0', '1.1', '2.0']}[eco]
    v0, v1, v2 = ver
    R = lambda p, v, req: P('/releases', {**e, 'package': p, 'version': v, 'day': 0, 'requires': req}, 'tf')
    r = [R('libz', v0, []), R('libz', v1, []), R('libz', v2, []),
         R('api', v0, [{'package': 'libz', 'range': rg(None, v1)}]), R('worker', v0, [{'package': 'libz', 'range': rg(None, v1)}]),
         R('api', v2, [{'package': 'libz', 'range': rg(v1, None)}]), R('worker', v2, [{'package': 'libz', 'range': rg(v1, v2)}])]
    assert all(x.status_code == 201 for x in r), [x.text for x in r]
    P('/advisories', {**e, 'advisory_id': 'A1', 'package': 'libz', 'ranges': [rg(None, v1)], 'severity': 80, 'likelihood': 1, 'day': 0}, 'tf')
    P('/deployments/d1/scans', {'day': 1, 'packages': [{**e, 'package': 'libz', 'version': v0}, {**e, 'package': 'api', 'version': v0}, {**e, 'package': 'worker', 'version': v0}]}, 'ts')
    return ver
for eco in ('plain', 'wren', 'heron', 'crane'):
    for slots in (0, 1, 2, 3, 4, 10):
        ver = setup(eco)
        ex = G('/exposures').json()['exposures']
        if slots == 0:
            chk(eco + ' via', ex and ex[0]['via'] == ['api', 'worker'], ex)
        r = P('/plans', {'day': 2, 'slots': slots}, 'to')
        ups = r.json()['plan']['upgrades']
        got = {(u['package'], u['version']) for u in ups}
        if slots >= 3:
            chk('%s slots=%d closes via all three' % (eco, slots), got == {('libz', ver[1]), ('api', ver[2]), ('worker', ver[2])}, got)
        else:
            chk('%s slots=%d no breaking plan' % (eco, slots), all(p != 'libz' for p, v in got) or got == {('libz', ver[1])}, got)
            # libz 1.1.0 alone: api/worker (1.0) require < 1.1 -> breaks requirement on upgraded libz -> not allowed
            chk('%s slots=%d no lone libz' % (eco, slots), ('libz', ver[1]) not in got and ('libz', ver[2]) not in got, got)
print('FAILS', bad)
