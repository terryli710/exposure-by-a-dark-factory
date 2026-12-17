"""Targeted edge checks for Exposure stage 1 (auditor).  usage: edges.py URL"""
import sys, json, itertools, concurrent.futures as cf
import httpx
U = sys.argv[1]
c = httpx.Client(base_url=U, timeout=10)
fails = []
n = itertools.count(1)
def K(): return 'e%d' % next(n)
def req(m, p, tok=None, body=None, key='auto', raw=None, hdr=None):
    h = dict(hdr or {})
    if tok is not None: h['Authorization'] = 'Bearer ' + tok
    if key == 'auto' and m == 'POST' and not p.startswith('/_test'): key = K()
    if key not in (None, 'auto'): h['Idempotency-Key'] = key
    kw = {'content': raw, 'headers': {**h, 'Content-Type': 'application/json'}} if raw is not None else {'json': body, 'headers': h} if body is not None else {'headers': h}
    r = c.request(m, p, **kw)
    try: j = r.json() if r.content else None
    except Exception: j = None
    return r.status_code, j
def chk(name, got, st, code=None, body=None):
    s, j = got
    ok = s == st
    if code is not None:
        ok = ok and isinstance(j, dict) and j.get('error', {}).get('code') == code and isinstance(j['error'].get('message'), str)
    if body is not None: ok = ok and j == body
    if not ok:
        fails.append(name); print('FAIL', name, 'expected', st, code, '' if body is None else body, 'got', s, json.dumps(j)[:300])
RB = lambda **kw: {**{'teams': [{'team_id': 't1', 'token': 'T1'}, {'team_id': 't2', 'token': 'T2'}],
    'deployments': [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [3, 0]},
                    {'deployment_id': 'd1-x', 'team_id': 't1', 'criticality': 2, 'windows': [1]},
                    {'deployment_id': 'd2', 'team_id': 't2', 'criticality': 5, 'windows': [6, 2, 4]}],
    'feed_token': 'F', 'scanner_token': 'S', 'ops_token': 'O'}, **kw}
def reset(b=None):
    r = req('POST', '/_test/reset', body=b or RB()); assert r[0] == 204, r
reset()
# ---- reset validation
bad = [RB(teams=[{'team_id': 't1', 'token': 'a'}, {'team_id': 't1', 'token': 'b'}]),
       RB(feed_token='O'), RB(feed_token=''), RB(extra=1),
       RB(deployments=[{'deployment_id': 'd1', 'team_id': 'nope', 'criticality': 3, 'windows': [0]}]),
       RB(deployments=[{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 6, 'windows': [0]}]),
       RB(deployments=[{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': []}]),
       RB(deployments=[{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [1, 1]}]),
       RB(deployments=[{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [7]}]),
       RB(deployments=[{'deployment_id': 'd/1', 'team_id': 't1', 'criticality': 3, 'windows': [1]}]),
       RB(deployments=[{'deployment_id': 'd1\n', 'team_id': 't1', 'criticality': 3, 'windows': [1]}]),
       RB(deployments=[{'deployment_id': 'd1', 'team_id': 't1', 'criticality': True, 'windows': [1]}]),
       RB(deployments=[{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [1], 'x': 1}]),
       {k: v for k, v in RB().items() if k != 'ops_token'}]
for i, b in enumerate(bad):
    chk('reset bad %d' % i, req('POST', '/_test/reset', body=b), 422, 'validation_failed')
chk('reset raw garbage', req('POST', '/_test/reset', raw='{nope'), 422, 'validation_failed')
chk('summary still works after bad resets', req('GET', '/summary', 'O'), 200, body={'day': 0, 'open_exposures': 0, 'overdue': 0, 'exploited_open': 0, 'risk': 0})
chk('reset empty lists ok', req('POST', '/_test/reset', body=RB(teams=[], deployments=[])), 204)
reset()
# ---- auth
chk('no token', req('GET', '/summary'), 401, 'unauthenticated')
chk('bad token', req('GET', '/summary', 'zz'), 401, 'unauthenticated')
for h in ['bearer O', 'Bearer  O', 'BEARER O', 'Basic O', 'Bearer', 'O']:
    s = req('GET', '/summary', hdr={'Authorization': h})[0]
    print('  auth header %r -> %d' % (h, s))
chk('403 team summary', req('GET', '/summary', 'T1'), 403, 'forbidden')
chk('403 ops release', req('POST', '/releases', 'O', {'package': 'a', 'version': '1.0.0', 'day': 0}), 403, 'forbidden')
chk('403 feed plan', req('POST', '/plans', 'F', {'day': 0, 'slots': 1}), 403, 'forbidden')
chk('403 scanner exposures', req('GET', '/exposures', 'S'), 403, 'forbidden')
chk('403 beats 404 path', req('GET', '/deployments/nope', 'F'), 403, 'forbidden')
chk('403 beats 422', req('POST', '/plans', 'F', {'day': 'x'}), 403, 'forbidden')
chk('404 beats 422 (scan unknown dep bad body)', req('POST', '/deployments/nope/scans', 'S', {'x': 1}), 404, 'not_found')
chk('401 beats 403', req('POST', '/plans', 'bad', {'day': 0, 'slots': 1}), 401, 'unauthenticated')
chk('team other dep 404', req('GET', '/deployments/d2', 'T1'), 404, 'not_found')
chk('team own dep', req('GET', '/deployments/d1', 'T1'), 200, body={'deployment': {'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [3, 0], 'packages': [], 'last_scan_day': None}})
chk('team ex filter other 404', req('GET', '/exposures?deployment_id=d2', 'T1'), 404, 'not_found')
chk('ops ex filter unknown 404', req('GET', '/exposures?deployment_id=zz', 'O'), 404, 'not_found')
chk('unknown route', req('GET', '/nothing', 'O'), 404, 'not_found')
# ---- releases and versions
def rel(p, v, d=0, **kw): return req('POST', '/releases', 'F', {'package': p, 'version': v, 'day': d}, **kw)
chk('release ok', rel('libz', '1.2.0'), 201, body={'release': {'package': 'libz', 'version': '1.2.0', 'day': 0}})
chk('already_released', rel('libz', '1.2.0'), 409, 'already_released')
for v in ['01.0.0', '1.0', '1.0.0.0', '1.0.0-rc', ' 1.0.0', '1.0.0\n', '1.0.0 ', '+1.0.0', '-1.0.0', '1.a.0', '1.0.1234567890', '１.0.0', '١.0.0', '', 5, None, '1..0', 'v1.0.0']:
    chk('bad version %r' % (v,), rel('libz', v), 422, 'validation_failed')
for v in ['0.0.0', '999999999.999999999.999999999', '1.10.0', '1.9.0', '10.0.0']:
    chk('good version %r' % v, rel('libz', v), 201)
for p in ['A', '-a', 'a_b', 'a.b', 'a\n', '', 'a' * 65, 5]:
    chk('bad pkg %r' % (p,), rel(p, '1.0.0'), 422, 'validation_failed')
chk('pkg 64', rel('a' * 64, '1.0.0'), 201); chk('pkg digit start', rel('0a-b', '1.0.0'), 201)
chk('release extra field', req('POST', '/releases', 'F', {'package': 'a', 'version': '1.0.0', 'day': 0, 'x': 1}), 422, 'validation_failed')
chk('release missing day', req('POST', '/releases', 'F', {'package': 'a', 'version': '3.0.0'}), 422, 'validation_failed')
for d in [-1, 1.5, '1', True, None, 1.0]:
    chk('bad day %r' % (d,), rel('a', '4.0.0', d), 422, 'validation_failed')
chk('raw bad json', req('POST', '/releases', 'F', raw='[1,'), 422, 'validation_failed')
chk('body array', req('POST', '/releases', 'F', raw='[]'), 422, 'validation_failed')
chk('no key', req('POST', '/releases', 'F', {'package': 'a', 'version': '5.0.0', 'day': 0}, key=None), 422, 'validation_failed')
chk('empty key', req('POST', '/releases', 'F', {'package': 'a', 'version': '5.0.0', 'day': 0}, key=''), 422, 'validation_failed')
chk('key 201', rel('a', '5.0.0', key='k' * 201), 422, 'validation_failed')
chk('key 200', rel('a', '5.0.0', key='k' * 200), 201)
chk('key 200 replay', rel('a', '5.0.0', key='k' * 200), 201, body={'release': {'package': 'a', 'version': '5.0.0', 'day': 0}})
chk('key reuse body', rel('a', '5.0.1', key='k' * 200), 409, 'idempotency_key_reuse')
chk('key reuse path', req('POST', '/advisories', 'F', {'advisory_id': 'ZZ', 'package': 'a', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 1, 'likelihood': 1, 'day': 0}, key='k' * 200), 409, 'idempotency_key_reuse')
chk('key scoped to caller (ops same key ok)', req('POST', '/plans', 'O', {'day': 0, 'slots': 1}, key='k' * 200), 201)
chk('422 key stays free', rel('a', 'bad', key='free1'), 422); chk('free key usable', rel('a', '5.0.2', key='free1'), 201)
# big day
big = 2 ** 70
chk('big day release', rel('big', '1.0.0', big), 201, body={'release': {'package': 'big', 'version': '1.0.0', 'day': big}})
chk('summary big day', req('GET', '/summary', 'O'), 200, body={'day': big, 'open_exposures': 0, 'overdue': 0, 'exploited_open': 0, 'risk': 0})
chk('stale after big', rel('big', '1.0.1', 5), 409, 'stale_time')
reset()
# ---- advisories
for p, vs in [('libz', ['1.0.0', '1.1.0', '1.2.0', '1.10.0', '1.9.0', '2.0.0'])]:
    for v in vs: assert rel(p, v)[0] == 201
def adv(i, p='libz', rg=None, sev=75, lik=120, d=3, **kw):
    return req('POST', '/advisories', 'F', {'advisory_id': i, 'package': p, 'ranges': rg if rg is not None else [{'introduced': '1.0.0', 'fixed': '1.2.0'}], 'severity': sev, 'likelihood': lik, 'day': d}, **kw)
chk('adv ok', adv('A1'), 201, body={'advisory': {'advisory_id': 'A1', 'package': 'libz', 'ranges': [{'introduced': '1.0.0', 'fixed': '1.2.0'}], 'severity': 75, 'likelihood': 120, 'published_day': 3, 'exploited_day': None}})
chk('adv exists', adv('A1'), 409, 'already_exists')
chk('adv case-different id ok', adv('a1'), 201)
chk('adv unreleased pkg', adv('A2', p='nothing'), 201)
R = lambda i, f: {'introduced': i, 'fixed': f}
for name, rg in [('empty ranges', []), ('11 ranges', [R('1.0.0', None)] * 11), ('eq', [R('1.0.0', '1.0.0')]), ('inverted', [R('2.0.0', '1.0.0')]), ('missing key', [{'fixed': '1.0.0'}]), ('extra key', [{'introduced': None, 'fixed': None, 'x': 1}]), ('bad ver', [R('1.0', None)]), ('not list', {'a': 1})]:
    chk('adv bad ranges ' + name, adv('B1', rg=rg), 422, 'validation_failed')
chk('adv 10 ranges', adv('B10', rg=[R('1.0.0', None)] * 10), 201)
for k, v in [('sev', -1), ('sev', 101), ('sev', 75.0), ('sev', True), ('lik', -1), ('lik', 1001), ('lik', 1.5), ('lik', '5')]:
    kw = {'sev': v} if k == 'sev' else {'lik': v}
    chk('adv bad %s %r' % (k, v), adv('B2', **kw), 422, 'validation_failed')
chk('adv sev 0 lik 0', adv('B3', sev=0, lik=0), 201); chk('adv sev 100 lik 1000', adv('B4', sev=100, lik=1000), 201)
chk('adv id 64', adv('x' * 64), 201); chk('adv id 65', adv('x' * 65), 422, 'validation_failed')
chk('adv id slash', adv('a/b'), 422, 'validation_failed'); chk('adv id nl', adv('a\n'), 422, 'validation_failed')
chk('exploited unknown', req('POST', '/advisories/zzz/exploited', 'F', {'day': 5}), 404, 'not_found')
chk('exploited 404 beats 422', req('POST', '/advisories/zzz/exploited', 'F', {'x': 5}), 404, 'not_found')
chk('exploited ok', req('POST', '/advisories/A1/exploited', 'F', {'day': 9}), 200)
chk('exploited again', req('POST', '/advisories/A1/exploited', 'F', {'day': 10}), 409, 'already_exploited')
chk('get adv', req('GET', '/advisories/A1', 'O'), 200); chk('get adv team 403', req('GET', '/advisories/A1', 'T1'), 403, 'forbidden')
chk('get adv unknown', req('GET', '/advisories/zz', 'O'), 404, 'not_found')
reset()
# ---- scans / exposures / ordering
for v in ['1.0.0', '1.1.0', '1.2.0', '1.10.0', '1.9.0', '2.0.0']: assert rel('libz', v)[0] == 201
assert rel('aaa', '1.0.0')[0] == 201 and rel('m1', '1.0.0')[0] == 201 and rel('m-1', '1.0.0')[0] == 201
def scan(d, pk, day=4, **kw): return req('POST', '/deployments/%s/scans' % d, 'S', {'day': day, 'packages': [{'package': p, 'version': v} for p, v in pk]}, **kw)
chk('scan sorted', scan('d1', [('m1', '1.0.0'), ('libz', '1.0.0'), ('aaa', '1.0.0'), ('m-1', '1.0.0')]), 200, body={'deployment': {'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [3, 0], 'packages': [{'package': p, 'version': '1.0.0'} for p in ['aaa', 'libz', 'm-1', 'm1']], 'last_scan_day': 4}})
chk('scan dup 422', scan('d1', [('libz', '1.0.0'), ('libz', '1.1.0')]), 422, 'validation_failed')
chk('scan dup beats unknown', scan('d1', [('zz', '1.0.0'), ('zz', '1.0.0')]), 422, 'validation_failed')
chk('scan unknown release', scan('d1', [('libz', '1.0.0'), ('libz2', '1.0.0')]), 409, 'unknown_release')
chk('scan unknown version', scan('d1', [('libz', '1.0.1')]), 409, 'unknown_release')
chk('unknown_release left deployment', req('GET', '/deployments/d1', 'O'), 200)
j = req('GET', '/deployments/d1', 'O')[1]['deployment']
if len(j['packages']) != 4 or j['last_scan_day'] != 4: fails.append('partial scan'); print('FAIL partial scan applied', j)
chk('scan unknown dep', scan('nope', []), 404, 'not_found'); chk('scan stale', scan('d1', [], day=3), 409, 'stale_time')
chk('stale beats unknown_release', scan('d1', [('zz', '1.0.0')], day=3), 409, 'stale_time')
assert adv('A1', d=4)[0] == 201
assert req('POST', '/advisories', 'F', {'advisory_id': 'A2', 'package': 'libz', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 90, 'likelihood': 1, 'day': 5}, key=K())[0] == 201
assert scan('d1-x', [('libz', '1.1.0')], day=6)[0] == 200
assert scan('d2', [('libz', '1.0.0')], day=6)[0] == 200
e = req('GET', '/exposures', 'O')[1]
order = [(x['deployment_id'], x['advisory_id']) for x in e['exposures']]
print('  exposures order', order)
if order != sorted(order) or order != [('d1', 'A1'), ('d1', 'A2'), ('d1-x', 'A1'), ('d1-x', 'A2'), ('d2', 'A1'), ('d2', 'A2')]: fails.append('order'); print('FAIL order')
chk('after d1/A2', req('GET', '/exposures?after=d1/A2&limit=1', 'O'), 200)
r = req('GET', '/exposures?after=d1/A2&limit=1', 'O')[1]
if [(x['deployment_id'], x['advisory_id']) for x in r['exposures']] != [('d1-x', 'A1')] or r['has_more'] is not True: fails.append('after tuple'); print('FAIL after tuple', r)
r = req('GET', '/exposures?after=d1-x/A2&limit=100', 'O')[1]
if [(x['deployment_id'], x['advisory_id']) for x in r['exposures']] != [('d2', 'A1'), ('d2', 'A2')] or r['has_more'] is not False: fails.append('after tuple 2'); print('FAIL', r)
r = req('GET', '/exposures?after=d1/A1&deployment_id=d1', 'O')[1]
if [(x['advisory_id']) for x in r['exposures']] != ['A2']: fails.append('after+filter'); print('FAIL', r)
r = req('GET', '/exposures?limit=6', 'O')[1]
if r['has_more'] is not False or len(r['exposures']) != 6: fails.append('has_more exact'); print('FAIL', r)
r = req('GET', '/exposures', 'T2')[1]
if [x['deployment_id'] for x in r['exposures']] != ['d2', 'd2']: fails.append('team2'); print('FAIL', r)
for q in ['limit=0', 'limit=501', 'limit=abc', 'limit=', 'limit=1&limit=2', 'after=x', 'after=a/b/c', 'after=/b', 'after=a/', 'after=', 'limit=-1', 'limit=1.0', 'after=a%2Fb%2Fc']:
    chk('exposures ?' + q, req('GET', '/exposures?' + q, 'O'), 422, 'validation_failed')
chk('limit 500 ok', req('GET', '/exposures?limit=500', 'O'), 200); chk('unknown query ignored', req('GET', '/exposures?foo=1', 'O'), 200)
e = req('GET', '/exposures?deployment_id=d1', 'O')[1]['exposures']
print('  d1 exposures', [(x['advisory_id'], x['opened_day'], x['fix_by'], x['version']) for x in e])
if [(x['advisory_id'], x['opened_day'], x['fix_by']) for x in e] != [('A1', 4, 34), ('A2', 5, 12)]: fails.append('fix_by'); print('FAIL fix_by')
# version bump inside range keeps exposure
assert scan('d1', [('libz', '1.1.0')], day=7)[0] == 200
e = req('GET', '/exposures?deployment_id=d1', 'O')[1]['exposures']
if [(x['advisory_id'], x['opened_day'], x['fix_by'], x['version']) for x in e] != [('A1', 4, 34, '1.1.0'), ('A2', 5, 12, '1.1.0')]: fails.append('bump in range'); print('FAIL bump', e)
# close and reopen same day
assert scan('d1', [], day=8)[0] == 200
e = req('GET', '/exposures?deployment_id=d1', 'O')[1]['exposures']
if e != []: fails.append('close'); print('FAIL close', e)
assert scan('d1', [('libz', '1.0.0')], day=8)[0] == 200
e = req('GET', '/exposures?deployment_id=d1', 'O')[1]['exposures']
if [(x['advisory_id'], x['opened_day'], x['fix_by']) for x in e] != [('A1', 8, 38), ('A2', 8, 15)]: fails.append('reopen'); print('FAIL reopen', e)
# overdue boundary: A2 d1 fix_by 15
assert rel('zz', '1.0.0', 15)[0] == 201
s = req('GET', '/summary', 'O')[1]
e = req('GET', '/exposures?deployment_id=d1', 'O')[1]['exposures']
if any(x['overdue'] for x in e) or s['day'] != 15: fails.append('overdue at fix_by'); print('FAIL overdue==fix_by', s, e)
assert rel('zz', '1.0.1', 16)[0] == 201
e = req('GET', '/exposures?deployment_id=d1', 'O')[1]['exposures']
if [x['overdue'] for x in e] != [False, True]: fails.append('overdue after'); print('FAIL overdue', e)
s = req('GET', '/summary', 'O')[1]
print('  summary', s)
# ---- tokens
chk('tok team', req('POST', '/tokens', 'O', {'team_id': 't1', 'token': 'N1', 'day': 20}), 200, body={'token': {'team_id': 't1', 'day': 20}})
chk('old team token 401', req('GET', '/deployments/d1', 'T1'), 401, 'unauthenticated'); chk('new team token', req('GET', '/deployments/d1', 'N1'), 200)
chk('held token 409', req('POST', '/tokens', 'O', {'team_id': 't2', 'token': 'T1', 'day': 20}), 409, 'token_taken')
chk('own token 409', req('POST', '/tokens', 'O', {'team_id': 't1', 'token': 'N1', 'day': 20}), 409, 'token_taken')
chk('role token 409', req('POST', '/tokens', 'O', {'team_id': 't2', 'token': 'F', 'day': 20}), 409, 'token_taken')
chk('ops token 409', req('POST', '/tokens', 'O', {'team_id': 't2', 'token': 'O', 'day': 20}), 409, 'token_taken')
chk('unknown team 404', req('POST', '/tokens', 'O', {'team_id': 'nope', 'token': 'Q', 'day': 20}), 404, 'not_found')
chk('unknown team beats taken', req('POST', '/tokens', 'O', {'team_id': 'nope', 'token': 'F', 'day': 20}), 404, 'not_found')
chk('feed form', req('POST', '/tokens', 'O', {'feed': True, 'token': 'F2', 'day': 21}), 200, body={'token': {'feed': True, 'day': 21}})
chk('old feed 401', req('POST', '/releases', 'F', {'package': 'q', 'version': '1.0.0', 'day': 21}), 401, 'unauthenticated')
chk('new feed', req('POST', '/releases', 'F2', {'package': 'q', 'version': '1.0.0', 'day': 21}), 201)
chk('role scanner', req('POST', '/tokens', 'O', {'role': 'scanner', 'token': 'S2', 'day': 22}), 200, body={'token': {'role': 'scanner', 'day': 22}})
chk('role team invalid', req('POST', '/tokens', 'O', {'role': 'team', 'token': 'S3', 'day': 22}), 422, 'validation_failed')
chk('two designators', req('POST', '/tokens', 'O', {'feed': True, 'scanner': True, 'token': 'S3', 'day': 22}), 422, 'validation_failed')
chk('no designator', req('POST', '/tokens', 'O', {'token': 'S3', 'day': 22}), 422, 'validation_failed')
chk('feed false', req('POST', '/tokens', 'O', {'feed': False, 'token': 'S3', 'day': 22}), 422, 'validation_failed')
chk('empty token', req('POST', '/tokens', 'O', {'feed': True, 'token': '', 'day': 22}), 422, 'validation_failed')
chk('replay token keeps key after change', req('POST', '/releases', 'F2', {'package': 'q', 'version': '1.0.0', 'day': 21}, key='keepme'), 409)
chk('replay refusal', req('POST', '/releases', 'F2', {'package': 'q', 'version': '1.0.0', 'day': 21}, key='keepme'), 409, 'already_released')
assert req('POST', '/tokens', 'O', {'feed': True, 'token': 'F3', 'day': 22})[0] == 200
chk('key kept after token change', req('POST', '/releases', 'F3', {'package': 'q', 'version': '1.0.0', 'day': 21}, key='keepme'), 409, 'already_released')
chk('key replay of old day (stale) replays', req('POST', '/releases', 'F3', {'package': 'q', 'version': '1.0.0', 'day': 21}, key='keepme'), 409, 'already_released')
# ---- changes
chk('change empty', req('POST', '/deployments/d1/changes', 'O', {'day': 30}), 422, 'validation_failed')
chk('change bad crit', req('POST', '/deployments/d1/changes', 'O', {'day': 30, 'criticality': 0}), 422, 'validation_failed')
chk('change windows order', req('POST', '/deployments/d1/changes', 'O', {'day': 30, 'windows': [4, 1]}), 200)
d = req('GET', '/deployments/d1', 'O')[1]['deployment']
if d['windows'] != [4, 1] or d['criticality'] != 3: fails.append('change'); print('FAIL change', d)
# ---- plans
chk('plan day lower', req('POST', '/plans', 'O', {'day': 5, 'slots': 3}), 409, 'stale_time')
chk('plan slots 1001', req('POST', '/plans', 'O', {'day': 31, 'slots': 1001}), 422, 'validation_failed')
chk('plan slots -1', req('POST', '/plans', 'O', {'day': 31, 'slots': -1}), 422, 'validation_failed')
p = req('POST', '/plans', 'O', {'day': 32, 'slots': 0}); chk('plan slots 0', p, 201, body={'plan': {'day': 32, 'slots': 0, 'upgrades': []}})
chk('already planned', req('POST', '/plans', 'O', {'day': 32, 'slots': 5}), 409, 'already_planned')
p = req('POST', '/plans', 'O', {'day': 32 + 1, 'slots': 5}); print('  plan', p)
# ---- export/import
ex = req('GET', '/_test/export')
chk('export', ex, 200)
exj = ex[1]
before = [req('GET', '/summary', 'O'), req('GET', '/exposures', 'O')]
for name, doc in [('{}', {}), ('[]', []), ('reset body', RB()), ('empty', {'teams': [], 'deployments': []}), ('str', 'x')]:
    chk('import ' + name, req('POST', '/_test/import', body=doc), 422, 'validation_failed')
chk('import truncated', req('POST', '/_test/import', raw=json.dumps(exj)[:len(json.dumps(exj)) // 2]), 422, 'validation_failed')
if before != [req('GET', '/summary', 'O'), req('GET', '/exposures', 'O')]: fails.append('import changed'); print('FAIL bad import changed state')
mut = json.loads(json.dumps(exj))
def tweak(o):
    if isinstance(o, dict):
        for k in o:
            if isinstance(o[k], int) and not isinstance(o[k], bool): o[k] += 1; return True
            if tweak(o[k]): return True
    if isinstance(o, list):
        for x in o:
            if tweak(x): return True
    return False
tweak(mut)
print('  tampered import ->', req('POST', '/_test/import', body=mut)[0], '(any state afterwards is checked next)')
reset()
chk('import export', req('POST', '/_test/import', body=exj), 204)
print('  after import, summary equal?', req('GET', '/summary', 'O')[1] == before[0][1])
print('FAILS:', len(fails), fails)
