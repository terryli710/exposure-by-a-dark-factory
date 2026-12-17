"""usage: imptime.py URL [runs]  -- export the current state, then reset(with same fleet) + import N times, compare state before/after."""
import sys, time, httpx, json
url = sys.argv[1]; runs = int(sys.argv[2]) if len(sys.argv) > 2 else 3
h = httpx.Client(base_url=url, timeout=120)
H = {'Authorization': 'Bearer tops'}
def snap():
    out = {'summary': h.get('/summary', headers=H).json()}; ex = []; after = None
    while True:
        q = {'limit': 200}
        if after: q['after'] = after
        j = h.get('/exposures', params=q, headers=H).json(); ex += j['exposures']
        if not j['has_more']: break
        after = '%s/%s' % (ex[-1]['deployment_id'], ex[-1]['advisory_id'])
    out['exposures'] = ex
    out['deps'] = [h.get('/deployments/dep%03d' % i, headers=H).json() for i in range(0, 300, 7)]
    return out
t = time.time(); exp = h.get('/_test/export').content; print('export %.2fs %.1f MB' % (time.time() - t, len(exp) / 1e6))
before = snap(); print('before: exposures', len(before['exposures']))
doc = json.loads(exp)
for i in range(runs):
    t = time.time(); r = h.post('/_test/import', content=exp, headers={'Content-Type': 'application/json'}); dt = time.time() - t
    print('import run %d: %d in %.2fs' % (i + 1, r.status_code, dt), flush=True)
after = snap(); print('state after import equals before:', before == after)
t = time.time(); exp2 = h.get('/_test/export').content; print('second export equal:', exp2 == exp, '%.2fs' % (time.time() - t))
