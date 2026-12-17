"""Stage-1 export imported into stage 2 (auditor).  usage: python imp1.py DUMP.json URL2 [URL1]
URL1 (a live c7e3534 service in the state of the dump) is used to compare continued requests."""
import sys, json, copy, httpx
d = json.load(open(sys.argv[1]))
u2 = sys.argv[2]
u1 = sys.argv[3] if len(sys.argv) > 3 else None
c = httpx.Client(base_url=u2, timeout=30)
c1 = httpx.Client(base_url=u1, timeout=30) if u1 else None
bad = 0
def fail(*a):
    global bad
    bad += 1
    print('FAIL', *[str(x)[:300] for x in a])
def H(tok, key=None):
    h = {'Authorization': 'Bearer ' + tok}
    if key is not None:
        h['Idempotency-Key'] = key
    return h
ops = d['reset']['ops_token']
# garbage first (R20) on a service with other state: must leave state alone
r0 = c.get('/summary', headers=H(ops))
for junk in ['garbage', '{}', '[]', json.dumps(d['reset']), '{"teams":[],"deployments":[]}']:
    r = c.post('/_test/import', content=junk, headers={'Content-Type': 'application/json'})
    if r.status_code != 422: fail('junk import', junk[:30], r.status_code)
ex = json.dumps(d['export'])
r = c.post('/_test/import', content=ex[:len(ex)//2], headers={'Content-Type': 'application/json'})
if r.status_code != 422: fail('truncated', r.status_code)
mut = copy.deepcopy(d['export'])
s = json.dumps(mut)
# change one byte in the middle of the document (changed bytes must be refused)
i = len(s) // 2
while not s[i].isdigit(): i += 1
s2 = s[:i] + ('1' if s[i] != '1' else '2') + s[i+1:]
r = c.post('/_test/import', content=s2, headers={'Content-Type': 'application/json'})
print('changed byte import ->', r.status_code)
if r.status_code != 422: fail('changed-bytes import accepted', r.status_code)
r = c.post('/_test/reset', json=d['reset']); 
if r.status_code != 204: fail('reset', r.status_code)
# put something else in state so import must remove it
c.post('/_test/reset', json=d['reset'])
t0 = __import__('time').time()
r = c.post('/_test/import', content=ex, headers={'Content-Type': 'application/json'})
print('import', r.status_code, '%.2fs' % (__import__('time').time() - t0))
if r.status_code != 204: fail('import', r.status_code, r.text); sys.exit(1)
# summary / exposures
r = c.get('/summary', headers=H(ops))
if r.json() != d['summary']: fail('summary', r.json(), d['summary'])
exps, after = [], None
while True:
    p = {'limit': 500}
    if after: p['after'] = after
    j = c.get('/exposures', headers=H(ops), params=p).json()
    exps += j['exposures']
    if not j['has_more']: break
    after = exps[-1]['deployment_id'] + '/' + exps[-1]['advisory_id']
old = d['exposures']['exposures']
if len(old) != len(exps) and not d['exposures']['has_more']: fail('exposure count', len(old), len(exps))
for a, b in zip(old, exps):
    x = dict(a); x['ecosystem'] = 'plain'
    if b != {k: x[k] for k in sorted(x)} and b != x: fail('exposure', a, b); break
print('exposures', len(exps))
# replay of every completed response
nrep = nbad = 0
for rec in d['records']:
    h = H(rec['token'], rec['key'])
    r = c.request('POST', rec['path'], headers=h, json=rec['body'])
    nrep += 1
    try: j = r.json()
    except Exception: j = None
    if r.status_code != rec['status'] or j != rec['response']:
        nbad += 1
        if nbad < 5: fail('replay', rec['path'], rec['body'], rec['status'], rec['response'], '->', r.status_code, j)
        continue
    # byte level: no ecosystem anywhere in the old body
    if b'ecosystem' in r.content: fail('ecosystem key in replay', rec['path']); 
    # same key, other body -> reuse
    b2 = dict(rec['body']); b2['day'] = rec['body'].get('day', 0) + 1
    if 'day' in rec['body']:
        r = c.request('POST', rec['path'], headers=h, json=b2)
        if r.status_code != 409 or r.json()['error']['code'] != 'idempotency_key_reuse':
            nbad += 1
            if nbad < 5: fail('key reuse', rec['path'], r.status_code, r.text[:100])
print('replayed', nrep, 'bad', nbad)
# reads show ecosystem plain
for dep in list(d['reset']['deployments'])[:4]:
    j = c.get('/deployments/' + dep['deployment_id'], headers=H(ops)).json()['deployment']
    if any(p.get('ecosystem') != 'plain' for p in j['packages']): fail('dep ecosystem', j)
adv = [r for r in d['records'] if r['path'] == '/advisories' and r['status'] == 201]
if adv:
    j = c.get('/advisories/' + adv[0]['body']['advisory_id'], headers=H(ops)).json()['advisory']
    if j.get('ecosystem') != 'plain': fail('advisory ecosystem', j)
# continuation: identical new requests on both
if c1 is not None:
    day = d['day'] + 5
    def both(method, path, body, tok, key=None):
        kw = {} if body is None else {'json': body}
        r2 = c.request(method, path, headers=H(tok, key), **kw)
        r1 = c1.request(method, path, headers=H(tok, key), **kw)
        j1, j2 = r1.json(), r2.json()
        def strip(x):
            if isinstance(x, dict): return {k: strip(v) for k, v in x.items() if k != 'ecosystem'}
            if isinstance(x, list): return [strip(v) for v in x]
            return x
        if r1.status_code != r2.status_code or strip(j1) != strip(j2):
            fail('continuation', method, path, body, r1.status_code, j1, '||', r2.status_code, j2)
        return r2
    import ast
    cur = {ast.literal_eval(k) if False else None: None for k in []}
    tokmap = {}
    for t, cl in d['tokens'].items():
        tokmap[ast.literal_eval(cl) if isinstance(cl, str) else tuple(cl)] = t
    # d['tokens'] was dumped as str(token) -> caller tuple: keys are tokens, values callers
    tokmap = {}
    for t, cl in d['tokens'].items():
        tokmap[tuple(cl)] = t
    feed, scan, opst = tokmap[('feed',)], tokmap[('scanner',)], tokmap[('ops',)]
    deps = [x['deployment_id'] for x in d['reset']['deployments']]
    n = 0
    for i, dep in enumerate(deps):
        both('GET', '/deployments/' + dep, None, opst)
    both('POST', '/releases', {'package': 'zzcont', 'version': '1.0.0', 'day': day}, feed, 'c1')
    both('POST', '/releases', {'package': 'zzcont', 'version': '1.0.0', 'day': day}, feed, 'c2')
    both('POST', '/releases', {'package': 'zzcont', 'version': '2.0.0', 'day': day}, feed, 'c3')
    both('POST', '/advisories', {'advisory_id': 'ZZ1', 'package': 'zzcont', 'ranges': [{'introduced': None, 'fixed': '2.0.0'}], 'severity': 95, 'likelihood': 10, 'day': day}, feed, 'c4')
    for dep in deps[:6]:
        cur_run = c.get('/deployments/' + dep, headers=H(opst)).json()['deployment']['packages']
        pk = [{'package': x['package'], 'version': x['version']} for x in cur_run] + [{'package': 'zzcont', 'version': '1.0.0'}]
        both('POST', '/deployments/%s/scans' % dep, {'day': day + 1, 'packages': pk}, scan, 'cs-' + dep)
    both('GET', '/summary', None, opst)
    both('GET', '/exposures?limit=500', None, opst)
    both('POST', '/advisories/ZZ1/exploited', {'day': day + 2}, feed, 'c5')
    both('GET', '/summary', None, opst)
    both('POST', '/releases', {'package': 'zzcont', 'version': '1.0.0', 'day': 1}, feed, 'c6')
    both('POST', '/deployments/%s/changes' % deps[0], {'day': day + 3, 'criticality': 5}, opst, 'c7')
    both('GET', '/summary', None, opst)
    print('continuation compared')
sys.exit(1 if bad else 0)
