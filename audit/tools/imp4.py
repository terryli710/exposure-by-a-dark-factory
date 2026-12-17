import httpx, json, sys, random, time
S3, S4 = 'http://127.0.0.1:18402', 'http://127.0.0.1:18400'
c3 = httpx.Client(base_url=S3, timeout=30); c4 = httpx.Client(base_url=S4, timeout=30)
n = [0]
def req(c, m, path, tok=None, body=None, key=None):
    h = {}
    if tok: h['Authorization'] = 'Bearer ' + tok
    if m == 'POST':
        n[0] += 1; h['Idempotency-Key'] = key or 'i4-%d' % n[0]
    r = c.request(m, path, headers=h, **({'json': body} if body is not None else {}))
    return r.status_code, (r.json() if r.content else None)
bad = [0]
def chk(tag, got, exp):
    if got != exp:
        bad[0] += 1; print('FAIL', tag, 'expected', exp, 'got', str(got)[:300])
    else: print('ok  ', tag)
OPS = 'tops'
st, j = req(c3, 'GET', '/summary', OPS); H = j['day']; print('stage-3 highest day H =', H, j)
# new tokens on the stage-3 service
for who, tok in (('feed', 'nf1'), ('scanner', 'ns1')):
    st, j = req(c3, 'POST', '/tokens', OPS, {who: True, 'token': tok, 'day': H}); print('token', who, st)
# a request with a key whose response must be repeated exactly after the import
st, advr = req(c3, 'POST', '/advisories', 'nf1', dict(advisory_id='ZZ1', package='libz', ranges=[dict(introduced=None, fixed='9.9.9')], severity=50, likelihood=10, day=H), key='rp-adv')
print('stage-3 advisory', st, advr)
st, dep = req(c3, 'GET', '/deployments/d1', OPS); print(st, str(dep)[:150])
exps3 = {}
asofs = sorted(set([H, H - 1, 0, 5, H // 2, random.Random(1).randint(0, H), random.Random(2).randint(0, H)]))
for a in asofs:
    st, j = req(c3, 'GET', '/exposures?limit=500&as_of=%d' % a, OPS); exps3[a] = j
    st, j = req(c3, 'GET', '/summary?as_of=%d' % a, OPS); exps3[('s', a)] = j
st, doc = req(c3, 'GET', '/_test/export')
open('doc3.json', 'w').write(json.dumps(doc))
t = time.time(); st, j = req(c4, 'POST', '/_test/import', None, doc); print('import into stage 4:', st, '%.2fs' % (time.time() - t), j)
chk('import 204', st, 204)
for a in asofs:
    st, j = req(c4, 'GET', '/exposures?limit=500&as_of=%d' % a, OPS)
    if st != 200: print('as_of', a, st, j); continue
    for e in j['exposures']: e.pop('accepted_until', None)
    chk('as_of %d exposures equal stage 3' % a, j, exps3[a])
    st, j = req(c4, 'GET', '/summary?as_of=%d' % a, OPS); chk('as_of %d summary equal' % a, j, exps3[('s', a)])
    st, j = req(c4, 'GET', '/summary?as_of=%d&known=%d' % (a, H), OPS); chk('known=H as_of %d summary' % a, j, exps3[('s', a)])
st, j = req(c4, 'POST', '/advisories', 'nf1', dict(advisory_id='ZZ1', package='libz', ranges=[dict(introduced=None, fixed='9.9.9')], severity=50, likelihood=10, day=H), key='rp-adv')
chk('replayed advisory body exactly as before the export', (st, j), (201, advr) if isinstance(advr, dict) and False else (201, advr))
st, j = req(c4, 'GET', '/advisories/ZZ1', OPS); print('GET advisory after import', st, j)
chk('advisory has amended_day/withdrawn_day null', (j['advisory'].get('amended_day', 'MISSING'), j['advisory'].get('withdrawn_day', 'MISSING')), (None, None))
for a in (H - 1,):
    st, j = req(c4, 'GET', '/exposures?as_of=%d&known=%d' % (a, a), OPS); chk('known H-1 as_of H-1 -> 422', st, 422)
st, j = req(c4, 'GET', '/exposures?as_of=%d&known=%d' % (H, H), OPS); chk('known H as_of H -> 200', st, 200)
st, j = req(c4, 'GET', '/exposures?as_of=%d&known=%d' % (H - 1, H), OPS); print('as_of H-1 known H ->', st)
st, j = req(c4, 'GET', '/exposures?as_of=5&known=%d' % (H - 1), OPS); chk('known H-1 as_of 5 -> 422', st, 422)
st, j = req(c4, 'GET', '/exposures?as_of=5&known=5', OPS); chk('known 5 below H -> 422', st, 422)
# scans
st, d1 = req(c4, 'GET', '/deployments/d1', OPS)
pk = d1['deployment']['packages']
def scan(day, tok='ns1'): return req(c4, 'POST', '/deployments/d1/scans', tok, dict(day=day, packages=[dict(ecosystem=p['ecosystem'], package=p['package'], version=p['version']) for p in pk]))
st, j = scan(H - 1); chk('scan H-1 -> stale_time', (st, j['error']['code'] if st != 200 else None), (409, 'stale_time'))
st, j = scan(H - 14); chk('scan H-14 (inside 14 but below H) -> stale_time', st, 409)
st, j = scan(H); chk('scan H -> 200', st, 200)
# raise highest to H+5 and check H-1 and H again
st, j = req(c4, 'POST', '/releases', 'nf1', dict(package='zzq', version='1.0.0', day=H + 5)); print('release H+5', st)
st, j = scan(H - 1); chk('scan H-1 with highest H+5 -> stale_time', st, 409)
st, j = scan(H); chk('scan H with highest H+5 -> 200', st, 200)
st, j = scan(H + 1); chk('scan H+1 -> 200', st, 200)
st, j = scan(H + 5 - 15 if H + 5 - 15 >= H else H - 1); print('scan far below ->', st)
# export from the imported service, reset, import again: floors hold
st, doc4 = req(c4, 'GET', '/_test/export')
st, _ = req(c4, 'POST', '/_test/reset', None, dict(teams=[dict(team_id='x', token='xx')], deployments=[], feed_token='1f', scanner_token='1s', ops_token='1o'))
st, j = req(c4, 'POST', '/_test/import', None, doc4); chk('re-import of own export', st, 204)
st, j = scan(H - 1); chk('after re-import: scan H-1 -> 409', st, 409)
st, j = req(c4, 'GET', '/exposures?as_of=5&known=5', OPS); chk('after re-import: known 5 -> 422', st, 422)
st, j = req(c4, 'GET', '/exposures?as_of=%d&known=%d' % (H, H + 5), OPS); chk('after re-import: known H+5 -> 200', st, 200)
print('failures', bad[0])
