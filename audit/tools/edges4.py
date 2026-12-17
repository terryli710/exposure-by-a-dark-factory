"""Stage-3 edge checks (hand-computed expectations).  usage: edges4.py URL"""
import sys, httpx, json
cl = httpx.Client(base_url=sys.argv[1], timeout=20)
n = [0]; bad = [0]
def P(path, body, tok, key=None):
    n[0] += 1
    return cl.post(path, json=body, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key or 'e%d' % n[0]})
def G(path, tok='to', params=None):
    return cl.get(path, headers={'Authorization': 'Bearer ' + tok}, params=params)
def chk(name, cond, info=''):
    if not cond:
        bad[0] += 1; print('FAIL', name, str(info)[:400])
def reset(deps=None):
    deps = deps or [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [0, 1, 2, 3, 4, 5, 6]}]
    assert cl.post('/_test/reset', json={'teams': [{'team_id': 't1', 'token': 'tt1'}, {'team_id': 't2', 'token': 'tt2'}], 'deployments': deps, 'feed_token': 'tf', 'scanner_token': 'ts', 'ops_token': 'to'}).status_code == 204
rg = lambda a=None, b=None: {'introduced': a, 'fixed': b}
rq = lambda p, a=None, b=None: {'package': p, 'range': rg(a, b)}
def rel(p, v, req=None, day=0, eco=None, tok='tf', key=None):
    b = {'package': p, 'version': v, 'day': day}
    if req is not None: b['requires'] = req
    if eco: b['ecosystem'] = eco
    return P('/releases', b, tok, key)
def scan(d, pk, day, eco=None):
    return P('/deployments/%s/scans' % d, {'day': day, 'packages': [{'package': p, 'version': v, **({'ecosystem': eco} if eco else {})} for p, v in pk]}, 'ts')
def adv(i, p, a=None, b=None, day=0, sev=50):
    return P('/advisories', {'advisory_id': i, 'package': p, 'ranges': [rg(a, b)], 'severity': sev, 'likelihood': 1, 'day': day}, 'tf')
def exps(**kw): 
    r = G('/exposures', params=kw); return r.json()['exposures'] if r.status_code == 200 else r

# ---- requirements validation (obligations 1-17)
reset()
r = rel('app', '1.0.0'); chk('no requires -> []', r.status_code == 201 and r.json()['release']['requires'] == [], r.text)
ten = [rq('n%d' % i, '1.0.0', '2.0.0') for i in range(10)]
r = rel('app', '1.1.0', ten); chk('10 ok', r.status_code == 201 and r.json()['release']['requires'] == ten, r.text)
r = rel('app', '1.2.0', ten + [rq('n10', '1.0.0')]); chk('11 -> 422', r.status_code == 422, r.text)
for name, v in [('null', None), ('obj', {}), ('str', 'x'), ('num', 3)]:
    r = P('/releases', {'package': 'app', 'version': '1.3.0', 'day': 0, 'requires': v}, 'tf'); chk('requires=%s 422' % name, r.status_code == 422, r.text)
for name, e in [('extra key', {**rq('x'), 'ecosystem': 'plain'}), ('missing range', {'package': 'x'}), ('missing package', {'range': rg()}),
                ('bad pkg', rq('Libz')), ('empty pkg', rq('')), ('65 pkg', rq('a' * 65)), ('num pkg', {'package': 5, 'range': rg()}),
                ('self', rq('app')), ('range missing key', {'package': 'x', 'range': {'introduced': None}}), ('range extra key', {'package': 'x', 'range': {'introduced': None, 'fixed': None, 'z': 1}}),
                ('bad version', rq('x', '1.0')), ('not increasing', rq('x', '2.0.0', '1.0.0')), ('equal bounds', rq('x', '1.0.0', '1.0.0')), ('non-obj', 'x')]:
    r = rel('app', '1.4.0', [e]); chk('invalid: ' + name, r.status_code == 422, (r.status_code, r.text))
r = rel('app', '1.4.0', [rq('x'), rq('x', '1.0.0')]); chk('duplicate package 422', r.status_code == 422, r.text)
r = rel('app', '1.4.0', [rq('x', '1.0.0+a' if False else None, None)]); chk('both null ok', r.status_code == 201, r.text)
# ecosystem grammar of bounds
r = rel('app', '1.0.0', [rq('x', '1.0', '2.0')], eco='wren'); chk('wren bound 1.0 -> 422', r.status_code == 422, r.text)
r = rel('app', '1.0.0', [rq('x', '1.0', '2.0')], eco='heron'); chk('heron bound ok', r.status_code == 201 and r.json()['release']['requires'] == [rq('x', '1.0', '2.0')], r.text)
r = rel('app', '1.0.0', [rq('x', '1:2-3', '1:2-4')], eco='crane'); chk('crane bound ok', r.status_code == 201, r.text)
r = rel('app', '1.0.0', [rq('x', '1.0', '1.0.0')], eco='heron', key='kk-same'); chk('heron same-version bounds 422', r.status_code == 422, r.text)
r = rel('app', '1.0.0', [rq('x', '1.0.0+a', '2.0.0+b')], eco='wren'); chk('wren bounds echoed as written', r.status_code == 201 and r.json()['release']['requires'] == [rq('x', '1.0.0+a', '2.0.0+b')], r.text)
r = rel('app2', '1.0.0', [rq('x', '1', None)], eco='plain'); chk('plain bound 1 -> 422', r.status_code == 422, r.text)
# request order echoed
r = rel('app3', '1.0.0', [rq('b'), rq('a')]); chk('order kept', r.json()['release']['requires'] == [rq('b'), rq('a')], r.text)
# 422 not remembered, replay, key reuse
r = rel('app4', '1.0.0', [rq('app4')], key='kA'); chk('422 first', r.status_code == 422)
r = rel('app4', '1.0.0', [rq('z')], key='kA'); chk('same key valid after 422', r.status_code == 201, r.text)
r2 = rel('app4', '1.0.0', [rq('z')], key='kA'); chk('replay equal', r2.status_code == 201 and r2.json() == r.json(), r2.text)
r3 = rel('app4', '1.0.0', [rq('y')], key='kA'); chk('same key, other requires -> reuse', r3.status_code == 409 and r3.json()['error']['code'] == 'idempotency_key_reuse', r3.text)
r4 = rel('app4', '1.0.0.0'.replace('.0.0.0', '.0.0'), [rq('y')], key='kB'); chk('already_released even with other requires', r4.status_code == 409 and r4.json()['error']['code'] == 'already_released', r4.text)
# stale/order: 422 before stale
P('/plans', {'day': 5, 'slots': 1}, 'to')
r = rel('app5', '1.0.0', [rq('app5')], day=1); chk('422 before stale_time', r.status_code == 422, r.text)
r = rel('app5', '1.0.0', [rq('q')], day=1); chk('stale 409', r.status_code == 409 and r.json()['error']['code'] == 'stale_time', r.text)
r = rel('app5', '1.0.0', [rq('q')], day=1, tok='ts'); chk('403 first', r.status_code == 403, r.text)

# ---- via and top-level (obligations 21-36)
reset()
for p in ('a', 'b', 'c', 'd', 'e'): rel(p, '1.0.0')
rel('a', '2.0.0', [rq('b'), rq('c')]); rel('b', '2.0.0', [rq('d')]); rel('c', '2.0.0', [rq('d')]); rel('e', '2.0.0', [rq('d', None, '1.0.0')])  # e requires d outside range: still an edge (P1)
adv('A1', 'd', None, '9.0.0', day=0)
scan('d1', [('a', '2.0.0'), ('b', '2.0.0'), ('c', '2.0.0'), ('d', '1.0.0'), ('e', '2.0.0')], 1)
x = exps(); chk('diamond via [a,e]', len(x) == 1 and x[0]['via'] == ['a', 'e'], x)
# unrun requirement: no edge
scan('d1', [('a', '2.0.0'), ('d', '1.0.0')], 2)
x = exps(); chk('a requires b,c not run; d top-level itself -> [d]', x[0]['via'] == ['d'], x)
scan('d1', [('b', '2.0.0'), ('d', '1.0.0')], 3); x = exps(); chk('b->d : via [b]', x[0]['via'] == ['b'], x)
chk('exposure kept through via change', x[0]['opened_day'] == 0 or x[0]['opened_day'] == 1, x)
od = x[0]['opened_day']
scan('d1', [('d', '1.0.0')], 4); x = exps(); chk('alone -> [d]; same opened_day', x[0]['via'] == ['d'] and x[0]['opened_day'] == od and x[0]['fix_by'] == x[0]['fix_by'], x)
# cycle
reset()
for p in ('x', 'y', 'w'): rel(p, '1.0.0')
rel('x', '2.0.0', [rq('y')]); rel('y', '2.0.0', [rq('x')]); rel('w', '2.0.0', [rq('x')])
adv('A1', 'x', None, '9.0.0'); adv('A2', 'y', None, '9.0.0')
scan('d1', [('x', '2.0.0'), ('y', '2.0.0')], 1); r = exps(); chk('cycle only: via []', [e['via'] for e in r] == [[], []], r)
scan('d1', [('x', '2.0.0'), ('y', '2.0.0'), ('w', '2.0.0')], 2); r = exps(); chk('cycle + top-level w: via [w] both', [e['via'] for e in r] == [['w'], ['w']], r)
# via at each as_of
r = exps(as_of=1); chk('as_of=1 via []', [e['via'] for e in r] == [[], []], r)
r = exps(as_of=2); chk('as_of=2 via [w]', [e['via'] for e in r] == [['w'], ['w']], r)
# multi-eco independence
reset()
rel('libz', '1.0.0', eco='wren'); rel('libz', '1.0', eco='crane'); rel('app', '1.0.0', [rq('libz')], eco='wren'); rel('app', '1.0', [rq('libz')], eco='crane')
P('/advisories', {'advisory_id': 'W', 'ecosystem': 'wren', 'package': 'libz', 'ranges': [rg()], 'severity': 50, 'likelihood': 1, 'day': 0}, 'tf')
P('/advisories', {'advisory_id': 'C', 'ecosystem': 'crane', 'package': 'libz', 'ranges': [rg()], 'severity': 50, 'likelihood': 1, 'day': 0}, 'tf')
P('/deployments/d1/scans', {'day': 1, 'packages': [{'ecosystem': 'wren', 'package': 'libz', 'version': '1.0.0'}, {'ecosystem': 'crane', 'package': 'libz', 'version': '1.0'}, {'ecosystem': 'wren', 'package': 'app', 'version': '1.0.0'}]}, 'ts')
r = {e['advisory_id']: e['via'] for e in exps()}; chk('eco independence: wren libz via app, crane libz via itself', r == {'W': ['app'], 'C': ['libz']}, r)

# ---- as_of syntax & order (obligations 63-67, 86-88)
reset(); rel('p', '1.0.0'); scan('d1', [('p', '1.0.0')], 7)
for bad_v in ['abc', '', '1.5', '-1', '+1', ' 1', '01', '1e2', '8', '99999999999999999999']:
    for path in ('/exposures', '/summary', '/deployments/d1'):
        r = G(path, params={'as_of': bad_v}); chk('as_of=%r on %s' % (bad_v, path), r.status_code == 422 and r.json()['error']['code'] == 'validation_failed', (r.status_code, r.text))
for path in ('/exposures', '/summary', '/deployments/d1'):
    for good in ('0', '7', '3'):
        r = G(path, params={'as_of': good}); chk('as_of=%s on %s' % (good, path), r.status_code == 200, r.text)
r = cl.get('/summary?as_of=1&as_of=1', headers={'Authorization': 'Bearer to'}); chk('repeated as_of 422', r.status_code == 422)
r = G('/summary', tok='tt1', params={'as_of': 'abc'}); chk('team summary 403 before as_of', r.status_code == 403, r.text)
r = G('/summary', tok='nope', params={'as_of': 'abc'}); chk('401 first', r.status_code == 401)
r = G('/deployments/nodep', params={'as_of': 'abc'}); chk('404 before as_of', r.status_code == 404, r.text)
r = G('/deployments/d1', tok='tt2', params={'as_of': 'abc'}); chk('other team 404 before as_of', r.status_code == 404, r.text)
r = G('/exposures', params={'limit': 0, 'as_of': 'abc'}); chk('limit and as_of both bad 422', r.status_code == 422)
r = G('/exposures', params={'as_of': '8'}); chk('as_of > highest 422', r.status_code == 422)
# refused request does not raise highest day
P('/deployments/d1/scans', {'day': 3, 'packages': []}, 'ts')  # stale 409
r = G('/exposures', params={'as_of': '8'}); chk('still 422 after stale refusal', r.status_code == 422)
r = P('/deployments/d1/scans', {'day': 9, 'packages': [{'package': 'nonexist', 'version': '1.0.0'}]}, 'ts'); chk('unknown_release 409', r.status_code == 409)
r = G('/summary', params={'as_of': '8'}); chk('409 does not raise day', r.status_code == 422, r.text)
r = G('/summary', params={'as_of': '7'}); chk('summary day=as_of', r.json()['day'] == 7, r.text)
r = G('/deployments/d1', params={'as_of': '6'}).json()['deployment']; chk('deployment as_of 6: no scan', r['last_scan_day'] is None and r['packages'] == [], r)
r = G('/deployments/d1', params={'as_of': '7'}).json()['deployment']; chk('deployment as_of 7: scan', r['last_scan_day'] == 7 and r['packages'] == [{'ecosystem': 'plain', 'package': 'p', 'version': '1.0.0'}], r)
# criticality / window history
reset(); rel('p', '1.0.0'); adv('A', 'p', None, '2.0.0', sev=50); scan('d1', [('p', '1.0.0')], 1)
P('/deployments/d1/changes', {'day': 20, 'criticality': 5, 'windows': [2]}, 'to'); P('/plans', {'day': 21, 'slots': 0}, 'to')
r19 = G('/summary', params={'as_of': 19}).json(); r20 = G('/summary', params={'as_of': 20}).json()
chk('risk crit 3 at 19: 3*50', r19['risk'] == 150 and r19['day'] == 19, r19); chk('risk crit 5 at 20: 5*50', r20['risk'] == 250, r20)
d19 = G('/deployments/d1', params={'as_of': 19}).json()['deployment']; chk('deployment as_of 19 old values', d19['criticality'] == 3 and d19['windows'] == [0, 1, 2, 3, 4, 5, 6], d19)
d20 = G('/deployments/d1', params={'as_of': 20}).json()['deployment']; chk('deployment as_of 20 new values', d20['criticality'] == 5 and d20['windows'] == [2], d20)
# exploited / overdue as of
P('/advisories/A/exploited', {'day': 30}, 'tf'); P('/plans', {'day': 40, 'slots': 0}, 'to')
x29 = exps(as_of=29)[0]; x30 = exps(as_of=30)[0]
chk('exploited as_of 29 false, 30 true', x29['exploited'] is False and x30['exploited'] is True, (x29, x30))
fb = x29['fix_by']; chk('fix_by = opened+90', fb == x29['opened_day'] + 90, x29)
chk('overdue by as_of', exps(as_of=40)[0]['overdue'] is False, exps(as_of=40)[0])
s29 = G('/summary', params={'as_of': 29}).json(); s30 = G('/summary', params={'as_of': 30}).json()
chk('weights 5*50 -> exploited x10 at 30', s29['risk'] == 250 and s30['risk'] == 2500 and s30['exploited_open'] == 1 and s29['exploited_open'] == 0, (s29, s30))
# closed and reopened
reset(); rel('p', '1.0.0'); rel('p', '2.0.0'); adv('A', 'p', None, '2.0.0'); scan('d1', [('p', '1.0.0')], 3); scan('d1', [('p', '2.0.0')], 5); scan('d1', [('p', '1.0.0')], 8)
chk('as_of 3,4 shown', len(exps(as_of=3)) == 1 and len(exps(as_of=4)) == 1 and exps(as_of=3)[0]['opened_day'] == 3)
chk('as_of 5,6,7 empty', all(len(exps(as_of=i)) == 0 for i in (5, 6, 7)))
x8 = exps(as_of=8); chk('as_of 8 new exposure opened 8', len(x8) == 1 and x8[0]['opened_day'] == 8, x8)
# same day out and in
reset(); rel('p', '1.0.0'); rel('p', '2.0.0'); adv('A', 'p', None, '2.0.0'); scan('d1', [('p', '1.0.0')], 3); scan('d1', [('p', '2.0.0')], 5); scan('d1', [('p', '1.0.0')], 5)
x5 = exps(as_of=5); chk('same-day out/in: new exposure day 5', len(x5) == 1 and x5[0]['opened_day'] == 5, x5)
chk('as_of 4 shows original day 3', exps(as_of=4)[0]['opened_day'] == 3)
# opened and closed within one day never shown
reset(); rel('p', '1.0.0'); rel('p', '2.0.0'); adv('A', 'p', None, '2.0.0'); scan('d1', [('p', '1.0.0')], 5); scan('d1', [('p', '2.0.0')], 5); P('/plans', {'day': 6, 'slots': 0}, 'to')
chk('same-day open/close never shown', all(len(exps(as_of=i)) == 0 for i in range(0, 7)))
# release req publication after scans: via changes only from release day (P12 shape)
reset(); rel('app', '1.0.0', day=0); rel('libz', '1.0.0', day=0); adv('A', 'libz', None, '2.0.0'); scan('d1', [('app', '1.0.0'), ('libz', '1.0.0')], 2)
rel('app', '2.0.0', [rq('libz')], day=4); scan('d1', [('app', '2.0.0'), ('libz', '1.0.0')], 4)
chk('via at as_of 3 ["libz"]; at 4 ["app"]', exps(as_of=3)[0]['via'] == ['libz'] and exps(as_of=4)[0]['via'] == ['app'], (exps(as_of=3), exps(as_of=4)))
print('FAILS', bad[0])
