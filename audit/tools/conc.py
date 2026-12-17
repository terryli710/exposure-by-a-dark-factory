"""Concurrency + kill checks.  usage: conc.py URL CONTAINER"""
import sys, json, time, subprocess, random, concurrent.futures as cf
import httpx
U, CN = sys.argv[1], sys.argv[2]
fails = []
def mk(): return httpx.Client(base_url=U, timeout=10, limits=httpx.Limits(max_connections=60))
c = mk()
RB = {'teams': [{'team_id': 't1', 'token': 'T1'}, {'team_id': 't2', 'token': 'T2'}],
      'deployments': [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [0, 1, 2, 3, 4, 5, 6]}],
      'feed_token': 'F', 'scanner_token': 'S', 'ops_token': 'O'}
def reset(): assert c.post('/_test/reset', json=RB).status_code == 204
def post(path, tok, body, key, cl=None):
    r = (cl or c).post(path, json=body, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key})
    return r.status_code, r.json()
def par(fn, items, n=50):
    with cf.ThreadPoolExecutor(n) as ex: return list(ex.map(fn, items))
def ok(name, cond, info=''):
    if not cond: fails.append(name); print('FAIL', name, info)
reset()
# 1 same key same body 50x
rs = par(lambda i: post('/releases', 'F', {'package': 'a', 'version': '1.0.0', 'day': 1}, 'same'), range(50))
ok('same key identical responses', all(r == rs[0] for r in rs) and rs[0][0] == 201, rs[:2])
# 2 different keys, same release
rs = par(lambda i: post('/releases', 'F', {'package': 'a', 'version': '2.0.0', 'day': 1}, 'dk%d' % i), range(50))
cnt = sorted(r[0] for r in rs); ok('one 201 rest 409', cnt.count(201) == 1 and cnt.count(409) == 49, cnt)
# 3 plans
rs = par(lambda i: post('/plans', 'O', {'day': 5, 'slots': 3}, 'pk%d' % i), range(30))
cnt = sorted(r[0] for r in rs); ok('one plan', cnt.count(201) == 1 and cnt.count(409) == 29 and all(r[1]['error']['code'] == 'already_planned' for r in rs if r[0] == 409), cnt)
rs = par(lambda i: post('/plans', 'O', {'day': 6, 'slots': 3}, 'psame'), range(30))
ok('same-key plan identical', all(r == rs[0] for r in rs) and rs[0][0] == 201)
# 4 token race
rs = par(lambda i: post('/tokens', 'O', {'team_id': 't1' if i % 2 else 't2', 'token': 'RACE', 'day': 7}, 'tr%d' % i), range(20))
cnt = sorted(r[0] for r in rs); ok('one token wins', cnt.count(200) == 1 and cnt.count(409) == 19, cnt)
# 5 mixed days
random.seed(3)
days = [random.randint(100, 160) for _ in range(50)]
rs = par(lambda i: (days[i], post('/releases', 'F', {'package': 'm%d' % i, 'version': '1.0.0', 'day': days[i]}, 'md%d' % i)), range(50))
acc = [d for d, r in rs if r[0] == 201]; ref = [(d, r) for d, r in rs if r[0] != 201]
top = c.get('/summary', headers={'Authorization': 'Bearer O'}).json()['day']
ok('day = max accepted', top == max(acc), (top, max(acc)))
ok('refusals are stale and lower', all(r[0] == 409 and r[1]['error']['code'] == 'stale_time' and d < top for d, r in ref), ref[:3])
ex = c.get('/_test/export').json()
reles = [json.loads(l) for l in ex['lines'][1:]]
got = sorted(l['b']['package'] for l in reles if l.get('o') == 'release' and l['b']['package'].startswith('m'))
ok('only accepted releases stored', got == sorted('m%d' % i for i, (d, r) in enumerate(rs) if r[0] == 201), (len(got), len(acc)))
print('  mixed days: accepted %d refused %d top %d' % (len(acc), len(ref), top))
# 6 SIGKILL under 8 writers
reset()
sent = {}
import threading
stop = threading.Event()
res = {}
def writer(w):
    cl = mk(); i = 0
    while not stop.is_set():
        i += 1; key = 'w%d-%d' % (w, i); body = {'package': 'kp%d' % w, 'version': '1.%d.0' % i, 'day': 0}
        res[key] = (body, None)
        try:
            r = cl.post('/releases', json=body, headers={'Authorization': 'Bearer F', 'Idempotency-Key': key})
            res[key] = (body, (r.status_code, r.json()))
        except Exception:
            return
ths = [threading.Thread(target=writer, args=(w,)) for w in range(8)]
[t.start() for t in ths]; time.sleep(1.5)
subprocess.run(['docker', 'kill', '-s', 'KILL', CN], check=True, capture_output=True); stop.set(); [t.join() for t in ths]
subprocess.run(['docker', 'start', CN], check=True, capture_output=True)
for _ in range(120):
    try:
        if c.get('/health').status_code == 200: break
    except Exception: pass
    time.sleep(.5)
c = mk()
bad = 0; unans = 0
for key, (body, resp) in res.items():
    r = post('/releases', 'F', body, key)
    if resp is None:
        unans += 1
        if r[0] != 201 or r[1] != {'release': {'ecosystem': 'plain', **body}}: bad += 1; print('  unanswered retry', key, r)
    elif r != resp: bad += 1; print('  answered mismatch', key, resp, r)
print('  kill test: %d requests, %d unanswered, bad=%d' % (len(res), unans, bad))
ok('kill retry', bad == 0)
n_rel = sum(1 for l in c.get('/_test/export').json()['lines'] if '"o":"release"' in l)
ok('no duplicates in log', n_rel == len(res), (n_rel, len(res)))
print('FAILS', fails)
