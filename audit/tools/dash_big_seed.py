import httpx, sys
h = httpx.Client(base_url='http://localhost:18400', timeout=30)
mode = sys.argv[1]
def P(t, path, b, k=[0]):
    k[0] += 1
    r = h.post(path, json=b, headers={'Authorization': 'Bearer ' + t, 'Idempotency-Key': 'b%d' % k[0]}); return r
if mode == 'empty':
    r = h.post('/_test/reset', json={'teams': [], 'deployments': [], 'feed_token': 'f', 'scanner_token': 's', 'ops_token': 'ops-demo'}); print(r.status_code)
if mode == 'big':
    deps = [{'deployment_id': 'dep%03d' % i, 'team_id': 'tm', 'criticality': 3, 'windows': [0]} for i in range(120)]
    h.post('/_test/reset', json={'teams': [{'team_id': 'tm', 'token': 'tt'}], 'deployments': deps, 'feed_token': 'f', 'scanner_token': 's', 'ops_token': 'ops-demo'})
    for e in ('plain', 'heron'):
        for v in (('1.0.0', '1.1.0') if e == 'plain' else ('1.0', '1.1')): r = P('f', '/releases', {'ecosystem': e, 'package': 'lib', 'version': v, 'day': 0}); print(r.status_code, r.text[:100])
    for i, e in enumerate(('plain', 'heron')):
        print(P('f', '/advisories', {'ecosystem': e, 'advisory_id': 'ADV-%d' % i, 'package': 'lib', 'ranges': [{'introduced': None, 'fixed': '1.1.0' if e == 'plain' else '1.1'}], 'severity': 95, 'likelihood': 5, 'day': 0}).status_code, end=' ')
    for d in deps:
        print(P('s', '/deployments/%s/scans' % d['deployment_id'], {'day': 3, 'packages': [{'ecosystem': 'plain', 'package': 'lib', 'version': '1.0.0'}, {'ecosystem': 'heron', 'package': 'lib', 'version': '1.0'}]}).status_code, end=' ')
    print(P('f', '/advisories/ADV-0/exploited', {'day': 4}).status_code)
if mode == 'odd':
    r = h.post('/_test/reset', json={'teams': [{'team_id': 'tm<i>', 'token': 'tt'}], 'deployments': [{'deployment_id': 'd<img src=x onerror=alert(1)>', 'team_id': 'tm<i>', 'criticality': 3, 'windows': [0]}], 'feed_token': 'f', 'scanner_token': 's', 'ops_token': 'ops-demo'}); print('reset', r.status_code, r.text[:200])
    print(P('f', '/releases', {'package': '<b>x</b>&amp;', 'version': '1.0', 'day': 0}).text[:200])
    print(P('f', '/releases', {'ecosystem': 'wren', 'package': 'p', 'version': '1.0.0-<b>', 'day': 0}).text[:200])
    print(P('f', '/releases', {'ecosystem': 'wren', 'package': 'p', 'version': '1.0.0-a.b-c+x', 'day': 0}).text[:200])
