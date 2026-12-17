"""Stage-2 import-time measurement. usage: hot2.py URL MODE(hot|random) DAYS [ECO]
hot: one package of ECO (default crane) with 3000 releases, 600 advisories x 10 ranges, all 300 deployments run it and
rescan it every day with a changing version (built against the method).  random: 100 packages across 4 ecosystems, random
versions, every deployment rescanned daily with changes (full volume, not built against anything).
Reports export size, import time (3 runs), and checks that state after import equals state before (exposures all pages, summary, deployments, export)."""
import sys, os, time, random, json, functools, httpx
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vers
url, mode, days = sys.argv[1], sys.argv[2], int(sys.argv[3]); eco = sys.argv[4] if len(sys.argv) > 4 else 'crane'
rng = random.Random(7)
h = httpx.Client(base_url=url, timeout=60)
teams = [{'team_id': 'team%02d' % i, 'token': 'tk%02d' % i} for i in range(20)]
deps = [{'deployment_id': 'dep%03d' % i, 'team_id': teams[i % 20]['team_id'], 'criticality': rng.randint(1, 5), 'windows': rng.sample(range(7), rng.randint(1, 4))} for i in range(300)]
body = {'teams': teams, 'deployments': deps, 'feed_token': 'tfeed', 'scanner_token': 'tscan', 'ops_token': 'tops'}
assert h.post('/_test/reset', json=body).status_code == 204
H = lambda t: {'Authorization': 'Bearer ' + t}
n = [0]
def post(t, path, b):
    n[0] += 1
    r = h.post(path, json=b, headers=dict(H(t), **{'Idempotency-Key': 'k%d' % n[0]}))
    return r
def longv(e):
    for _ in range(1000):
        s = vers.rnd(e, rng)
        if len(s) > 64: continue
        if vers.parse(e, s) is not None: return s
def distinct(e, k):
    seen = []
    while len(seen) < k * 1.3:
        seen.append(longv(e))
    key = functools.cmp_to_key(lambda a, b: vers.cmpt(e, a, b))
    seen = sorted(set(seen), key=key); out = []
    for s in seen:
        if not out or vers.cmpt(e, out[-1], s) != 0: out.append(s)
    return out[:k]
t0 = time.time()
if mode == 'hot':
    pk = {(eco, 'hot'): distinct(eco, 3000)}
    others = [(eco, 'pk%02d' % i) for i in range(29)]
    for o in others: pk[o] = distinct(eco, 3)
else:
    pk = {}
    for e in ('plain', 'wren', 'heron', 'crane'):
        for i in range(25): pk[(e, 'pk%02d' % i)] = distinct(e, 30)
def eb(p, d):
    return dict(d, **({'ecosystem': p[0]} if p[0] != 'plain' or rng.random() < .5 else {}))
for p, vs in pk.items():
    for v in vs:
        r = post('tfeed', '/releases', eb(p, {'package': p[1], 'version': v, 'day': 0})); assert r.status_code == 201, r.text
print('releases', sum(len(v) for v in pk.values()), '%.0fs' % (time.time() - t0), flush=True)
key = {p: functools.cmp_to_key(lambda a, b, e=p[0]: vers.cmpt(e, a, b)) for p in pk}
if mode == 'hot':
    advp = [(eco, 'hot')] * 600
else:
    advp = [rng.choice(list(pk)) for _ in range(600)]
for i, p in enumerate(advp):
    vs = pk[p]; rg = []
    for _ in range(10 if mode == 'hot' else rng.randint(1, 4)):
        a, b = sorted(rng.sample(range(len(vs)), 2))
        rg.append({'introduced': vs[a], 'fixed': vs[b]} if rng.random() < .8 else {'introduced': None, 'fixed': vs[b]})
    r = post('tfeed', '/advisories', eb(p, {'advisory_id': 'A%04d' % i, 'package': p[1], 'ranges': rg, 'severity': rng.randint(0, 100), 'likelihood': 5, 'day': 0})); assert r.status_code == 201, r.text
print('advisories done %.0fs' % (time.time() - t0), flush=True)
cur = {}
for d in deps:
    if mode == 'hot': ps = [('hot' if False else (eco, 'hot'))] + others
    else: ps = rng.sample(list(pk), 30)
    cur[d['deployment_id']] = {p: rng.choice(pk[p]) for p in ps}
def scan(d, day):
    r = post('tscan', '/deployments/%s/scans' % d, {'day': day, 'packages': [eb(p, {'package': p[1], 'version': v}) for p, v in cur[d].items()]}); assert r.status_code == 200, r.text
for d in cur: scan(d, 0)
print('initial scans %.0fs' % (time.time() - t0), flush=True)
for day in range(1, days + 1):
    for d in cur:
        # every deployment rescanned daily; hot package version changes, others sometimes
        p0 = (eco, 'hot') if mode == 'hot' else None
        for p in rng.sample(list(cur[d]), 3 if mode != 'hot' else 1): cur[d][p] = rng.choice(pk[p])
        if mode == 'hot': cur[d][(eco, 'hot')] = rng.choice(pk[(eco, 'hot')])
        scan(d, day)
    r = post('tops', '/plans', {'day': day, 'slots': 1000}); assert r.status_code == 201, r.text
    if day % 30 == 0: print('day %d req=%d %.0fs' % (day, n[0], time.time() - t0), flush=True)
def snap():
    out = {'summary': h.get('/summary', headers=H('tops')).json()}
    ex = []; after = None
    while True:
        q = {'limit': 500}
        if after: q['after'] = after
        j = h.get('/exposures', params=q, headers=H('tops')).json(); ex += j['exposures']
        if not j.get('has_more'): break
        last = ex[-1]; after = '%s/%s' % (last['deployment_id'], last['advisory_id'])
    out['exposures'] = ex
    out['deps'] = [h.get('/deployments/' + d['deployment_id'], headers=H('tops')).json() for d in deps[:40]]
    return out
t = time.time(); r = h.get('/_test/export'); exp = r.content; print('export %.2fs %.1f MB' % (time.time() - t, len(exp) / 1e6), flush=True)
before = snap()
for i in range(3):
    h.post('/_test/reset', json=body)
    t = time.time(); r = h.post('/_test/import', content=exp, headers={'Content-Type': 'application/json'}, timeout=120); dt = time.time() - t
    print('import run %d: %d in %.2fs' % (i + 1, r.status_code, dt), flush=True)
after = snap()
print('state after import equals before:', before == after, 'exposures', len(before['exposures']))
t = time.time(); exp2 = h.get('/_test/export').content; print('second export equal:', exp2 == exp, '%.2fs' % (time.time() - t))
