"""SIGKILL durability of requires/as_of history. usage: kill3.py URL CONTAINER"""
import sys, subprocess, time, httpx, json
url, ct = sys.argv[1], sys.argv[2]
h = httpx.Client(base_url=url, timeout=20)
bad = [0]
def chk(n, c, i=''):
    if not c: bad[0] += 1; print('FAIL', n, str(i)[:300])
def P(tok, path, b, key):
    r = h.post(path, json=b, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key}); return r.status_code, r.json()
def G(path, **kw): return h.get(path, headers={'Authorization': 'Bearer tops'}, params=kw)
body = {'teams': [{'team_id': 't1', 'token': 'tk1'}], 'deployments': [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [0, 1, 2, 3, 4, 5, 6]}], 'feed_token': 'tfeed', 'scanner_token': 'tscan', 'ops_token': 'tops'}
def wait():
    for _ in range(60):
        try:
            if h.get('/summary').status_code in (401, 200): return
        except Exception: pass
        time.sleep(1)
    raise SystemExit('service did not come back')
for rnd in range(5):
    h.post('/_test/reset', json=body)
    calls = []; res = []
    def add(c):
        calls.append(c); res.append(P(*c))
    add(('tfeed', '/releases', {'package': 'libz', 'version': '1.0.0', 'day': 1}, 'r1'))
    add(('tfeed', '/releases', {'package': 'app', 'version': '1.0.0', 'day': 1}, 'r2'))
    add(('tfeed', '/advisories', {'advisory_id': 'A', 'package': 'libz', 'ranges': [{'introduced': None, 'fixed': '2.0.0'}], 'severity': 50, 'likelihood': 1, 'day': 1}, 'r3'))
    add(('tscan', '/deployments/d1/scans', {'day': 2, 'packages': [{'package': 'libz', 'version': '1.0.0'}, {'package': 'app', 'version': '1.0.0'}]}, 'r4'))
    add(('tfeed', '/releases', {'package': 'app', 'version': '2.0.0', 'day': 4, 'requires': [{'package': 'libz', 'range': {'introduced': '1.0.0', 'fixed': None}}]}, 'r5'))
    add(('tscan', '/deployments/d1/scans', {'day': 4, 'packages': [{'package': 'libz', 'version': '1.0.0'}, {'package': 'app', 'version': '2.0.0'}]}, 'r6'))
    add(('tops', '/plans', {'day': 5, 'slots': 3}, 'r7'))
    pre = {p: G(p).json() for p in ('/exposures', '/summary', '/deployments/d1')}
    pre_as = {a: G('/exposures', as_of=a).json() for a in range(0, 6)}
    ex_pre = h.get('/_test/export').content
    subprocess.run(['docker', 'kill', '-s', 'KILL', ct], check=True, capture_output=True)
    subprocess.run(['docker', 'start', ct], check=True, capture_output=True)
    wait()
    for p in pre: chk('read after kill ' + p, G(p).json() == pre[p], (G(p).json(), pre[p]))
    for a in pre_as: chk('as_of %d after kill' % a, G('/exposures', as_of=a).json() == pre_as[a])
    chk('via app at 4', G('/exposures', as_of=4).json()['exposures'][0]['via'] == ['app'])
    chk('via libz at 3', G('/exposures', as_of=3).json()['exposures'][0]['via'] == ['libz'])
    n = 0
    for c, r0 in zip(calls, res):
        r2 = P(*c)
        if r2 != r0: n += 1; print('REPLAY MISMATCH', c[3], r0, r2)
    chk('replays equal after kill', n == 0)
    chk('export equal after kill', h.get('/_test/export').content == ex_pre)
print('FAILS', bad[0])
