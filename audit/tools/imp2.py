import json, httpx
h = httpx.Client(base_url='http://127.0.0.1:18400', timeout=60)
d = json.load(open('../rt3.json'))
h.post('/_test/reset', json=d['reset'])
r = h.post('/_test/import', content=d['export'], headers={'Content-Type': 'application/json'}); print('import stage-2 doc ->', r.status_code, json.loads(d['export']).get('format'))
bad = 0
for c, r0 in zip(d['calls'], d['res']):
    tok, path, b, key = c
    r2 = h.post(path, json=b, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key})
    if [r2.status_code, r2.json()] != [r0[0], r0[1]]: bad += 1; print('MISMATCH', key, r0, r2.status_code, r2.text[:200])
print('replays', len(d['calls']), 'mismatches', bad)
G = lambda p, **kw: h.get(p, headers={'Authorization': 'Bearer tops'}, params=kw)
print('as_of 4 ->', G('/summary', as_of=4).status_code, ' as_of 5 ->', G('/summary', as_of=5).status_code, ' known 4 as_of 5 ->', G('/summary', as_of=5, known=4).status_code, ' known 5 ->', G('/summary', as_of=5, known=5).status_code)
print('scan check: ', end='')
dep = G('/deployments/d1').json()['deployment']; pk = [dict(ecosystem=p['ecosystem'], package=p['package'], version=p['version']) for p in dep['packages']]
for day in (4, 5):
    r = h.post('/deployments/d1/scans', json=dict(day=day, packages=pk), headers={'Authorization': 'Bearer tscan', 'Idempotency-Key': 'zz%d' % day}); print(day, r.status_code, r.text[:80], end=' | ')
print()
for i in (1, 2): print('summary', G('/summary').json())
