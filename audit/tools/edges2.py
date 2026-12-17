"""Version-order and ecosystem edge checks over HTTP (auditor, stage 2).  usage: python edges2.py URL"""
import sys, json, httpx
import vers
url = sys.argv[1]
c = httpx.Client(base_url=url, timeout=20)
bad = 0
def fail(*a):
    global bad
    bad += 1
    print('FAIL', *[str(x)[:240] for x in a])
RESET = {'teams': [{'team_id': 't1', 'token': 'tt1'}, {'team_id': 't2', 'token': 'tt2'}],
         'deployments': [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': list(range(7))},
                         {'deployment_id': 'd2', 'team_id': 't1', 'criticality': 3, 'windows': list(range(7))},
                         {'deployment_id': 'd3', 'team_id': 't2', 'criticality': 2, 'windows': list(range(7))}],
         'feed_token': 'tfeed', 'scanner_token': 'tscan', 'ops_token': 'tops'}
assert c.post('/_test/reset', json=RESET).status_code == 204
n = [0]; day = [0]
def post(path, body, tok, key=None):
    n[0] += 1
    h = {'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key if key is not None else 'e%d' % n[0]}
    r = c.post(path, json=body, headers=h)
    try: j = r.json()
    except Exception: j = None
    return r.status_code, j
def get(path, tok='tops', **p):
    r = c.get(path, headers={'Authorization': 'Bearer ' + tok}, params=p)
    return r.status_code, r.json()
def code(r): return r[1]['error']['code'] if isinstance(r[1], dict) and 'error' in r[1] else None
def rel(e, p, v):
    b = {'package': p, 'version': v, 'day': day[0]}
    if e is not None: b['ecosystem'] = e
    return post('/releases', b, 'tfeed')
pc = [0]
def fresh(): pc[0] += 1; return 'pk%d' % pc[0]
# 1 validity tables through POST /releases
for e in vers.ECOS:
    for s in vers.VALID[e]:
        st, j = rel(e, fresh(), s)
        if st != 201: fail('valid rejected', e, repr(s), st, j)
        elif j['release'] != {'ecosystem': e, 'package': 'pk%d' % pc[0], 'version': s, 'day': 0}: fail('release body', j)
    for s in vers.INVALID[e]:
        st, j = rel(e, fresh(), s)
        if st != 422: fail('invalid accepted', e, repr(s), st)
# 64 / 65 chars
for e, base in (('wren', '1.0.0-'), ('crane', '1.'), ('heron', None), ('plain', None)):
    if base is None: continue
    s = base + 'a' * (64 - len(base)); t = s + 'a'
    if rel(e, fresh(), s)[0] != 201: fail('64 chars refused', e)
    if rel(e, fresh(), t)[0] != 422: fail('65 chars accepted', e)
# 2 ecosystem values
for bad_e in [None, '', 'Heron', 'plain ', 5, True, ['plain'], 'cran']:
    st, j = post('/releases', {'ecosystem': bad_e, 'package': fresh(), 'version': '1.0.0', 'day': 0}, 'tfeed')
    if st != 422: fail('bad ecosystem accepted', bad_e, st)
# 3 same-version pairs: second release is 409, scans of either spelling OK
for e, prs in vers.SAME.items():
    for a, b in prs:
        p = fresh()
        if rel(e, p, a)[0] != 201: fail('release a', e, a); continue
        st, j = rel(e, p, b)
        if st != 409 or code((st, j)) != 'already_released': fail('same version released twice', e, a, b, st, j)
        # same text in another ecosystem's package is a different package
        for e2 in vers.ECOS:
            if e2 != e and vers.parse(e2, a) is not None:
                if rel(e2, p, a)[0] != 201: fail('same name other ecosystem refused', e, e2, a)
        st, j = post('/deployments/d1/scans', {'day': 0, 'packages': [{'ecosystem': e, 'package': p, 'version': b}]}, 'tscan')
        if st != 200 or j['deployment']['packages'] != [{'ecosystem': e, 'package': p, 'version': b}]: fail('scan with other spelling', e, a, b, st, j)
        # yank by other spelling names the release as released
        st, j = post('/yanks', {'ecosystem': e, 'package': p, 'version': b, 'day': 0}, 'tfeed')
        if st != 200 or j['yank']['version'] != a: fail('yank other spelling', e, a, b, st, j)
        st, j = post('/yanks', {'ecosystem': e, 'package': p, 'version': a, 'day': 0}, 'tfeed')
        if st != 409 or code((st, j)) != 'already_yanked': fail('second yank', e, st, j)
        # range with equal bounds by order -> 422
        st, j = post('/advisories', {'advisory_id': 'R-' + p, 'ecosystem': e, 'package': p, 'ranges': [{'introduced': a, 'fixed': b}], 'severity': 50, 'likelihood': 1, 'day': 0}, 'tfeed')
        if st != 422: fail('equal-by-order range accepted', e, a, b, st)
# 4 order through exposures: a < b  => advisory fixed=b exposes a, not b; introduced=b exposes b not a
for e, prs in vers.LESS.items():
    for a, b in prs:
        for (lo, hi) in ((a, b),):
            p = fresh()
            rel(e, p, lo); rel(e, p, hi)
            aid = 'L-' + p
            st, j = post('/advisories', {'advisory_id': aid, 'ecosystem': e, 'package': p, 'ranges': [{'introduced': None, 'fixed': hi}], 'severity': 50, 'likelihood': 1, 'day': 0}, 'tfeed')
            if st != 201: fail('advisory', e, lo, hi, st, j); continue
            post('/deployments/d1/scans', {'day': 0, 'packages': [{'ecosystem': e, 'package': p, 'version': lo}]}, 'tscan')
            post('/deployments/d2/scans', {'day': 0, 'packages': [{'ecosystem': e, 'package': p, 'version': hi}]}, 'tscan')
            st, j = get('/exposures', deployment_id='d1', ecosystem=e)
            ids = [x['advisory_id'] for x in j['exposures']]
            if aid not in ids: fail('older version not exposed', e, lo, hi)
            st, j = get('/exposures', deployment_id='d2', ecosystem=e)
            if aid in [x['advisory_id'] for x in j['exposures']]: fail('newer version exposed', e, lo, hi)
            # reverse: introduced=hi
            aid2 = 'M-' + p
            post('/advisories', {'advisory_id': aid2, 'ecosystem': e, 'package': p, 'ranges': [{'introduced': hi, 'fixed': None}], 'severity': 50, 'likelihood': 1, 'day': 0}, 'tfeed')
            st, j = get('/exposures', deployment_id='d2', ecosystem=e)
            if aid2 not in [x['advisory_id'] for x in j['exposures']]: fail('introduced=hi misses hi', e, lo, hi)
            st, j = get('/exposures', deployment_id='d1', ecosystem=e)
            if aid2 in [x['advisory_id'] for x in j['exposures']]: fail('introduced=hi includes lo', e, lo, hi)
            # range bounds inverted: introduced=hi fixed=lo -> 422
            st, j = post('/advisories', {'advisory_id': 'I-' + p, 'ecosystem': e, 'package': p, 'ranges': [{'introduced': hi, 'fixed': lo}], 'severity': 50, 'likelihood': 1, 'day': 0}, 'tfeed')
            if st != 422: fail('inverted range accepted', e, lo, hi, st)
            # clean deployments
            for d in ('d1', 'd2'): post('/deployments/%s/scans' % d, {'day': 0, 'packages': []}, 'tscan')
# 5 deployment package order and same names in two ecosystems
p = 'zlib'
for e in ('wren', 'crane', 'heron', 'plain'):
    rel(e, p, {'wren': '1.0.0', 'crane': '1', 'heron': '1', 'plain': '1.0.0'}[e])
vv = {'wren': '1.0.0', 'crane': '1', 'heron': '1', 'plain': '1.0.0'}
st, j = post('/deployments/d3/scans', {'day': 0, 'packages': [{'ecosystem': e, 'package': p, 'version': vv[e]} for e in ('wren', 'plain', 'heron', 'crane')]}, 'tscan')
if st != 200 or [x['ecosystem'] for x in j['deployment']['packages']] != ['crane', 'heron', 'plain', 'wren']: fail('package order', j)
st, j = post('/deployments/d3/scans', {'day': 0, 'packages': [{'ecosystem': 'plain', 'package': p, 'version': '1.0.0'}, {'package': p, 'version': '1.0.0'}]}, 'tscan')
if st != 422: fail('plain written and omitted is one package', st)
st, j = post('/deployments/d3/scans', {'day': 0, 'packages': [{'ecosystem': 'heron', 'package': p, 'version': '1'}, {'ecosystem': 'heron', 'package': p, 'version': '1.0'}]}, 'tscan')
if st != 422: fail('same package twice with different spellings', st)
st, j = post('/deployments/d3/scans', {'day': 0, 'packages': [{'ecosystem': 'heron', 'package': p, 'version': '2'}]}, 'tscan')
if code((st, j)) != 'unknown_release' or st != 409: fail('unreleased version', st, j)
st, j = post('/deployments/d3/scans', {'day': 0, 'packages': [{'ecosystem': 'wren', 'package': p, 'version': '1'}]}, 'tscan')
if st != 422: fail('plain-looking version as wren', st)
# 6 yank errors
st, j = post('/yanks', {'ecosystem': 'heron', 'package': 'nosuch', 'version': '1.0', 'day': 0}, 'tfeed')
if st != 409 or code((st, j)) != 'unknown_release': fail('yank unknown package', st, j)
st, j = post('/yanks', {'package': 'zlib', 'version': '1.0.0', 'day': 0}, 'tops')
if st != 403: fail('yank by ops', st)
st, j = post('/yanks', {'package': 'zlib', 'version': '1.0.0', 'day': 0}, 'tfeed', key='')
if st != 422: fail('yank empty key', st)
# 7 freeze
for body, tok, want in [({'deployment_id': 'd1', 'from': 5, 'until': 5, 'day': 5}, 'tops', 201),
                         ({'deployment_id': 'd1', 'from': 4, 'until': 9, 'day': 5}, 'tops', 422),
                         ({'deployment_id': 'd1', 'from': 8, 'until': 7, 'day': 5}, 'tops', 422),
                         ({'deployment_id': 'd3', 'from': 8, 'until': 9, 'day': 5}, 'tt1', 404),
                         ({'deployment_id': 'nodep', 'from': 8, 'until': 9, 'day': 5}, 'tt1', 404),
                         ({'deployment_id': 'd1', 'from': 8, 'until': 9, 'day': 5}, 'tt1', 201),
                         ({'deployment_id': 'd1', 'from': 8, 'until': 9, 'day': 5}, 'tfeed', 403),
                         ({'deployment_id': 'd1', 'from': 8, 'until': 9, 'day': 5, 'x': 1}, 'tops', 422),
                         ({'deployment_id': 'd1', 'from': 8.0, 'until': 9, 'day': 5}, 'tops', 422),
                         ({'deployment_id': 'd1', 'from': 8, 'until': 9, 'day': 3}, 'tops', 409)]:
    st, j = post('/freezes', body, tok)
    if st != want: fail('freeze', body, tok, want, st, j)
print('edges2 done, failures:', bad)
sys.exit(1 if bad else 0)
