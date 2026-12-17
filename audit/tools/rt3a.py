"""Make a stage-2 export plus calls on a stage-2 service. usage: rt3a.py URL OUT.json"""
import sys, httpx, json
h = httpx.Client(base_url=sys.argv[1], timeout=60)
body = {'teams': [{'team_id': 't1', 'token': 'tk1'}], 'deployments': [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [0, 1, 2, 3, 4, 5, 6]}], 'feed_token': 'tfeed', 'scanner_token': 'tscan', 'ops_token': 'tops'}
assert h.post('/_test/reset', json=body).status_code == 204
def P(tok, path, b, key):
    r = h.post(path, json=b, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key}); return r.status_code, r.json()
calls = [
 ('tfeed', '/releases', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.0', 'day': 1}, 'a1'),
 ('tfeed', '/releases', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.1', 'day': 1}, 'a2'),
 ('tfeed', '/releases', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.2', 'day': 1}, 'a3'),
 ('tfeed', '/releases', {'package': 'app', 'version': '1.0.0', 'day': 1}, 'a3b'),
 ('tfeed', '/advisories', {'ecosystem': 'heron', 'advisory_id': 'X1', 'package': 'lz', 'ranges': [{'introduced': None, 'fixed': '1.2'}], 'severity': 50, 'likelihood': 5, 'day': 1}, 'a4'),
 ('tscan', '/deployments/d1/scans', {'day': 2, 'packages': [{'ecosystem': 'heron', 'package': 'lz', 'version': '1.0.0'}, {'package': 'app', 'version': '1.0.0'}]}, 'a5'),
 ('tfeed', '/yanks', {'ecosystem': 'heron', 'package': 'lz', 'version': '1.1', 'day': 2}, 'a6'),
 ('tops', '/freezes', {'deployment_id': 'd1', 'from': 3, 'until': 4, 'day': 2}, 'a8'),
 ('tops', '/freezes', {'deployment_id': 'nope', 'from': 3, 'until': 4, 'day': 2}, 'a9'),
 ('tops', '/plans', {'day': 3, 'slots': 5}, 'b1'),
 ('tops', '/plans', {'day': 5, 'slots': 5}, 'b2'),
 ('tk1', '/freezes', {'deployment_id': 'd1', 'from': 9, 'until': 8, 'day': 5}, 'b3'),
 ('tscan', '/deployments/d1/scans', {'day': 9, 'packages': [{'package': 'nonexist', 'version': '1.0.0'}]}, 'b4'),
]
res = [P(*c) for c in calls]
ex = h.get('/_test/export').content.decode()
g = {p: h.get(p, headers={'Authorization': 'Bearer tops'}).json() for p in ('/summary', '/exposures', '/deployments/d1')}
json.dump({'reset': body, 'calls': calls, 'res': res, 'export': ex, 'reads': g}, open(sys.argv[2], 'w'))
print('statuses', [r[0] for r in res])
