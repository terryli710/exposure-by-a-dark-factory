"""Import a stage-2 export (rt3a.py file) into a stage-3 service. usage: rt3b.py URL rt3.json"""
import sys, httpx, json
h = httpx.Client(base_url=sys.argv[1], timeout=60)
d = json.load(open(sys.argv[2]))
bad = [0]
def chk(n, c, i=''):
    if not c: bad[0] += 1; print('FAIL', n, str(i)[:300])
def P(tok, path, b, key):
    r = h.post(path, json=b, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key}); return r.status_code, r.json()
def G(path, **kw):
    return h.get(path, headers={'Authorization': 'Bearer tops'}, params=kw)
ex = d['export']
h.post('/_test/reset', json=d['reset'])
r = h.post('/_test/import', content=ex, headers={'Content-Type': 'application/json'}); chk('import 204', r.status_code == 204, r.text)
for p in ('/summary', '/exposures', '/deployments/d1'):
    chk('read ' + p, G(p).json() == d['reads'][p] or ('via' in str(d['reads'][p]) is False), (G(p).json(), d['reads'][p]))
# exposures now have via
e = G('/exposures').json()['exposures']; print('exposures', e)
chk('via added', all('via' in x for x in e))
# floor = 5
for a in (0, 1, 2, 3, 4):
    for p in ('/exposures', '/summary', '/deployments/d1'):
        r = G(p, as_of=a); chk('floor as_of=%d %s -> 422' % (a, p), r.status_code == 422 and r.json()['error']['code'] == 'validation_failed', (r.status_code, r.text))
for a in (5,):
    for p in ('/exposures', '/summary', '/deployments/d1'):
        r = G(p, as_of=a); chk('as_of=5 %s 200' % p, r.status_code == 200, r.text)
r = G('/summary', as_of=6); chk('as_of 6 > highest 422', r.status_code == 422)
# replay old keys: equal to old responses (no requires key in release response)
bad_r = 0
for c, r0 in zip(d['calls'], d['res']):
    r2 = P(*c)
    if r2[0] != r0[0] or r2[1] != r0[1]: bad_r += 1; print('REPLAY MISMATCH', c[3], r0, r2)
chk('replays equal', bad_r == 0)
# a new release after import: has requires []
r = P('tfeed', '/releases', {'package': 'new', 'version': '1.0.0', 'day': 5}, 'n1'); chk('new release requires []', r[0] == 201 and r[1]['release']['requires'] == [], r)
# stale day before highest
r = P('tfeed', '/releases', {'package': 'new', 'version': '1.1.0', 'day': 4}, 'n2'); chk('stale 409 after import', r[0] == 409 and r[1]['error']['code'] == 'stale_time', r)
# second export equal to a re-export after reset+import
ex2 = h.get('/_test/export').content.decode()
h.post('/_test/reset', json=d['reset'])
r = h.post('/_test/import', content=ex2, headers={'Content-Type': 'application/json'}); chk('import own export', r.status_code == 204, r.text)
chk('export equal after reimport', h.get('/_test/export').content.decode() == ex2)
# floor persists after stage-3 export import? own export has all days; floor = highest day 5
r = G('/summary', as_of=4); chk('floor still applies after stage-3 round trip (5)', r.status_code == 422, r.text)
# reset removes floor
h.post('/_test/reset', json=d['reset'])
r = G('/summary', as_of=0); chk('after reset as_of 0 ok', r.status_code == 200, r.text)
# altered / foreign docs
doc = json.loads(ex)
for name, mut in [('digest', lambda x: x.update(digest='0' * 64)), ('format', lambda x: x.update(format='exposure-export-9')), ('line', lambda x: x['lines'].__setitem__(1, x['lines'][1].replace('1', '2', 1)))]:
    x = json.loads(ex); mut(x)
    h.post('/_test/reset', json=d['reset'])
    P('tfeed', '/releases', {'package': 'keep', 'version': '1.0.0', 'day': 1}, 'keep1')
    before = h.get('/_test/export').content
    r = h.post('/_test/import', content=json.dumps(x), headers={'Content-Type': 'application/json'}); chk('altered %s 422' % name, r.status_code == 422, r.status_code)
    chk('altered %s leaves state' % name, h.get('/_test/export').content == before)
print('FAILS', bad[0])
