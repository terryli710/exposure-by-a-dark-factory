import httpx
h = httpx.Client(base_url='http://localhost:18400', timeout=30)
k = [0]
def P(t, path, b):
    k[0] += 1; r = h.post(path, json=b, headers={'Authorization': 'Bearer ' + t, 'Idempotency-Key': 'z%d' % k[0]}); return r
D0 = 9007199254740993
ids = ['d.1', 'd:2', 'd_3', 'd-4', 'd5']
r = h.post('/_test/reset', json={'teams': [{'team_id': 'tm', 'token': 'tt'}], 'deployments': [{'deployment_id': i, 'team_id': 'tm', 'criticality': 2, 'windows': [0]} for i in ids], 'feed_token': 'ff', 'scanner_token': 'ss', 'ops_token': 'ops-demo'}); print(r.status_code, r.text[:100])
advs = [('ADV.1', 95, False), ('ADV:2', 95, True), ('ADV_3', 95, False), ('ADV-4', 10, False), ('ADV5', 10, True)]
for i, (a, sev, ex) in enumerate(advs):
    p = 'lib%d' % (i + 1)
    for v in ('1.0.0', '1.1.0'): print(P('ff', '/releases', {'package': p, 'version': v, 'day': D0}).status_code, end=' ')
    print(P('ff', '/advisories', {'advisory_id': a, 'package': p, 'ranges': [{'introduced': None, 'fixed': '1.1.0'}], 'severity': sev, 'likelihood': 5, 'day': D0}).status_code, end=' ')
    print(P('ss', '/deployments/%s/scans' % ids[i], {'day': D0, 'packages': [{'package': p, 'version': '1.0.0'}]}).status_code, end=' ')
    if ex: print(P('ff', '/advisories/%s/exploited' % a, {'day': D0}).status_code, end=' ')
print(P('ff', '/releases', {'package': 'zz', 'version': '1.0.0', 'day': D0 + 8}).status_code)
print(h.get('/summary', headers={'Authorization': 'Bearer ops-demo'}).text)
print(h.get('/exposures', headers={'Authorization': 'Bearer ops-demo'}).text[:400])
