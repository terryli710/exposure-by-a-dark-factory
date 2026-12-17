"""Run the stage-1 oracle against a stage-1 service, then dump its export and the
completed responses (caller token, path, body, key, status, response) to a file.
usage: python s1dump.py URL1 OUT.json [seed] [steps]"""
import sys, json, argparse, types
import oracle
url, out = sys.argv[1], sys.argv[2]
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 7
steps = int(sys.argv[4]) if len(sys.argv) > 4 else 1500
a = types.SimpleNamespace(url=url, seed=seed, steps=steps, teams=4, deps=14, pkgs=6, check_every=50,
                          restart_cmd=None, restart_every=700, tokens_form='a')
r = oracle.Runner(a)
r.run()
exp = r.http.get('/_test/export')
assert exp.status_code == 200
recs = []
for (caller, key), (path, canon, st, resp) in r.m.idem.items():
    tok = r.token_of(caller)
    recs.append({'caller': list(caller), 'token': tok, 'path': path, 'body': json.loads(canon), 'key': key,
                 'status': st, 'response': resp})
json.dump({'reset': r.reset_body, 'export': exp.json(), 'records': recs,
           'summary': r.get('/summary', ('ops',))[1],
           'exposures': r.get('/exposures', ('ops',), params={'limit': 500})[1],
           'tokens': {str(k): v for k, v in r.m.tok.items()}, 'day': r.m.day}, open(out, 'w'))
print('dumped', len(recs), 'records; export bytes', len(exp.content))
