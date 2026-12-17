"""Stage-2 export/import round trip with keys: yank, freeze, release, scan, plan responses replay byte-equal after import."""
import sys, httpx, json
h = httpx.Client(base_url=sys.argv[1], timeout=60)
body = {'teams': [{'team_id': 't1', 'token': 'tk1'}], 'deployments': [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [0, 1, 2, 3, 4, 5, 6]}], 'feed_token': 'tfeed', 'scanner_token': 'tscan', 'ops_token': 'tops'}
h.post('/_test/reset', json=body)
def P(tok, path, b, key):
    r = h.post(path, json=b, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key}); return r.status_code, r.json()
calls = [
 ('tfeed', '/releases', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.0', 'day': 1}, 'a1'),
 ('tfeed', '/releases', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.1', 'day': 1}, 'a2'),
 ('tfeed', '/releases', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.2', 'day': 1}, 'a3'),
 ('tfeed', '/advisories', {'ecosystem': 'heron', 'advisory_id': 'X1', 'package': 'lz', 'ranges': [{'introduced': None, 'fixed': '1.2'}], 'severity': 50, 'likelihood': 5, 'day': 1}, 'a4'),
 ('tscan', '/deployments/d1/scans', {'day': 2, 'packages': [{'ecosystem': 'heron', 'package': 'lz', 'version': '1.0.0'}]}, 'a5'),
 ('tfeed', '/yanks', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.1', 'day': 2}, 'a6'),
 ('tfeed', '/yanks', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.1.0', 'day': 2}, 'a7'),
 ('tops', '/freezes', {'deployment_id': 'd1', 'from': 3, 'until': 4, 'day': 2}, 'a8'),
 ('tops', '/freezes', {'deployment_id': 'nope', 'from': 3, 'until': 4, 'day': 2}, 'a9'),
 ('tops', '/plans', {'day': 3, 'slots': 5}, 'b1'),
 ('tops', '/plans', {'day': 5, 'slots': 5}, 'b2'),
 ('tk1', '/freezes', {'deployment_id': 'd1', 'from': 9, 'until': 8, 'day': 5}, 'b3'),
]
res = [P(*c) for c in calls]
for c, r in zip(calls, res): print(c[3], r[0], json.dumps(r[1])[:110])
ex = h.get('/_test/export').content
h.post('/_test/reset', json=body)
r = h.post('/_test/import', content=ex, headers={'Content-Type': 'application/json'}); print('import', r.status_code)
bad = 0
for c, r in zip(calls, res):
    r2 = P(*c)
    if r2 != r: bad += 1; print('MISMATCH', c[3], r, r2)
c = calls[0]; r3 = P(c[0], c[1], dict(c[2], version='1.9'), c[3]); print('same key different body:', r3[0], r3[1])
print('replay mismatches', bad, 'second export equal', h.get('/_test/export').content == ex)
