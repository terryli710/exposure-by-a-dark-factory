"""Stage-4 explicit edge cases (check orders, limits, sequences S1-S13, S16-S18, S20) with expected values worked out by hand.
usage: edges5.py URL"""
import sys, json, httpx
U = sys.argv[1]
c = httpx.Client(base_url=U, timeout=30)
TK = dict(f='tk-f', s='tk-s', o='tk-o', a='tk-a', b='tk-b')
bad = [0]
nk = [0]


def reset(deps=None):
    deps = deps or [dict(deployment_id='d1', team_id='ta', criticality=3, windows=[0, 1, 2, 3, 4, 5, 6]),
                    dict(deployment_id='d2', team_id='tb', criticality=2, windows=[0, 1, 2, 3, 4, 5, 6])]
    r = c.post('/_test/reset', json=dict(teams=[dict(team_id='ta', token='tk-a'), dict(team_id='tb', token='tk-b')], deployments=deps,
                                          feed_token='tk-f', scanner_token='tk-s', ops_token='tk-o'))
    assert r.status_code == 204


def P(who, path, body, key=None, expect=None, tag=''):
    nk[0] += 1
    h = {'Authorization': 'Bearer ' + TK[who]} if who else {}
    if key != '':
        h['Idempotency-Key'] = key or 'e5-%d' % nk[0]
    r = c.post(path, json=body, headers=h)
    j = r.json() if r.content else None
    if expect is not None:
        ok(tag or '%s %s %s' % (path, json.dumps(body)[:80], who), r.status_code, j, expect)
    return r.status_code, j


def G(path, who='o'):
    r = c.get(path, headers={'Authorization': 'Bearer ' + TK[who]})
    return r.status_code, (r.json() if r.content else None)


def ok(tag, st, j, expect):
    code = j['error']['code'] if isinstance(j, dict) and 'error' in j else None
    good = (st == expect) if isinstance(expect, int) else ((st, code) == expect)
    if not good:
        bad[0] += 1
        print('FAIL', tag, 'expected', expect, 'got', st, json.dumps(j)[:200])
    return good


def eq(tag, got, exp):
    if got != exp:
        bad[0] += 1
        print('FAIL', tag, '\n   expected', json.dumps(exp)[:500], '\n   got     ', json.dumps(got)[:500])


def exps(q='', who='o'):
    st, j = G('/exposures' + q, who)
    assert st == 200, (q, st, j)
    return [(e['deployment_id'], e['advisory_id'], e['opened_day'], e['fix_by'], e['overdue'], e['exploited'], e['accepted_until']) for e in j['exposures']]


def summ(q=''):
    st, j = G('/summary' + q)
    assert st == 200, (q, st, j)
    return j


def rel(pk, v, day=0):
    P('f', '/releases', dict(package=pk, version=v, day=day), expect=201)


def adv(aid, pk, rg, sev, day, lik=0):
    P('f', '/advisories', dict(advisory_id=aid, package=pk, ranges=rg, severity=sev, likelihood=lik, day=day), expect=201)


def scan(dep, day, pk, expect=200):
    return P('s', '/deployments/%s/scans' % dep, dict(day=day, packages=[dict(package=p, version=v) for p, v in pk]), expect=expect)


R = lambda i=None, f=None: dict(introduced=i, fixed=f)
VULN = [R('1.0.0', '1.2.0')]

# ---------------- S1 late scan splits a run
reset()
rel('libz', '1.0.0'); rel('libz', '1.2.0')
adv('A1', 'libz', VULN, 75, 1)
scan('d1', 3, [('libz', '1.0.0')])
scan('d1', 10, [('libz', '1.0.0')])
eq('S1 before late', exps(), [('d1', 'A1', 3, 33, False, False, None)])   # run is continuous (same package version)
scan('d1', 6, [('libz', '1.2.0')])   # late, accepted after day-10 scan: split at 6..10
eq('S1 now', exps(), [('d1', 'A1', 10, 40, False, False, None)])
eq('S1 as_of 5', exps('?as_of=5'), [('d1', 'A1', 3, 33, False, False, None)])
eq('S1 as_of 7', exps('?as_of=7'), [])
eq('S1 as_of 10', exps('?as_of=10'), [('d1', 'A1', 10, 40, False, False, None)])
eq('S1 known 7 as_of 7', exps('?as_of=7&known=7'), [('d1', 'A1', 3, 33, False, False, None)])
eq('S1 known 10 as_of 7', exps('?as_of=7&known=10'), [])
eq('S1 known 5 as_of 5', exps('?as_of=5&known=5'), [('d1', 'A1', 3, 33, False, False, None)])
st, j = G('/deployments/d1')
eq('S1 last_scan_day', j['deployment']['last_scan_day'], 10)
eq('S1 packages', j['deployment']['packages'][0]['version'], '1.0.0')

# ---------------- S2 / S3
reset()
rel('libz', '1.0.0'); rel('libz', '1.2.0')
adv('A1', 'libz', VULN, 95, 8)
scan('d1', 12, [('libz', '1.0.0')])
eq('S3 now', exps(), [('d1', 'A1', 12, 19, False, False, None)])
scan('d1', 2, [('libz', '1.0.0')])      # late: older than the advisory -> from publication day 8
eq('S3 late', exps(), [('d1', 'A1', 8, 15, False, False, None)])
eq('S3 as_of 7', exps('?as_of=7'), [])
eq('S3 as_of 8', exps('?as_of=8'), [('d1', 'A1', 8, 15, False, False, None)])
scan('d2', 4, [('libz', '1.0.0')], expect=200)
eq('S3 d2 from 8', [e for e in exps() if e[0] == 'd2'], [('d2', 'A1', 8, 15, False, False, None)])
# 15 lower is stale
scan('d1', 12 - 15 + 0, [('libz', '1.0.0')], expect=(409, 'stale_time')) if False else None

# ---------------- S5 amendment moves fix_by; S6; S7; S8
reset()
rel('libz', '1.0.0'); rel('libz', '1.2.0')
adv('A1', 'libz', VULN, 95, 1)
scan('d1', 3, [('libz', '1.0.0')])
eq('S5 start', exps(), [('d1', 'A1', 3, 10, False, False, None)])
P('f', '/advisories/A1/amendments', dict(day=8, severity=20), expect=200)
eq('S5 amended', exps(), [('d1', 'A1', 3, 183, False, False, None)])
eq('S5 as_of 7', exps('?as_of=7'), [('d1', 'A1', 3, 10, False, False, None)])
eq('S5 as_of 8', exps('?as_of=8'), [('d1', 'A1', 3, 183, False, False, None)])
eq('S5 risk as_of 7 (3*95)', summ('?as_of=7')['risk'], 285)
eq('S5 risk as_of 11 (3*20)', summ('?as_of=11'), dict(day=8, open_exposures=1, overdue=0, exploited_open=0, risk=60)) if False else None
P('f', '/releases', dict(package='zz', version='1.0.0', day=11), expect=201)
eq('S5 summary now', summ(), dict(day=11, open_exposures=1, overdue=0, exploited_open=0, risk=60))
P('f', '/advisories/A1/amendments', dict(day=12, severity=95), expect=200)
eq('S5 back', exps(), [('d1', 'A1', 3, 10, True, False, None)])
eq('S5 summary back', summ(), dict(day=12, open_exposures=1, overdue=1, exploited_open=0, risk=3 * 95 * 5))
# S6 ranges close then re-cover
P('f', '/advisories/A1/amendments', dict(day=13, ranges=[R('1.0.0', '1.0.0')]), expect=(422, 'validation_failed'))
P('f', '/advisories/A1/amendments', dict(day=13, ranges=[R('0.5.0', '1.0.0')]), expect=200)
eq('S6 closed', exps(), [])
P('f', '/advisories/A1/amendments', dict(day=15, ranges=VULN), expect=200)
eq('S6 reopened', exps(), [('d1', 'A1', 15, 22, False, False, None)])
eq('S6 as_of 14', exps('?as_of=14'), [])
# S7 withdrawal
P('f', '/advisories/A1/withdrawal', dict(day=16), expect=200)
eq('S7 as_of 15', exps('?as_of=15'), [('d1', 'A1', 15, 22, False, False, None)])
eq('S7 as_of 16', exps('?as_of=16'), [])
eq('S7 known 15 as_of 15 hmm (withdraw day 16 > 15 -> not known)', exps('?as_of=16&known=16'), [])
st, j = G('/advisories/A1')
eq('S7 record', (j['advisory']['withdrawn_day'], j['advisory']['amended_day']), (16, 15))
P('f', '/advisories/A1/amendments', dict(day=17, severity=3), expect=(409, 'withdrawn'))
P('f', '/advisories/A1/withdrawal', dict(day=17), expect=(409, 'withdrawn'))
P('f', '/advisories/A1/exploited', dict(day=17), expect=(409, 'withdrawn'))
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=20, day=17), expect=(409, 'not_exposed'))
# S8 flag since
reset()
rel('libz', '1.0.0'); rel('libz', '1.2.0')
adv('A1', 'libz', VULN, 75, 2)
scan('d1', 3, [('libz', '1.0.0')])
P('f', '/releases', dict(package='zz', version='1.0.0', day=19), expect=201)
P('f', '/advisories/A1/exploited', dict(day=20, since=1), expect=(409, 'before_publication'))
P('f', '/advisories/A1/exploited', dict(day=20, since=21), expect=(422, 'validation_failed'))
P('f', '/advisories/A1/exploited', dict(day=20, since=-1), expect=(422, 'validation_failed'))
P('f', '/advisories/A1/exploited', dict(day=20, since=9.0), expect=(422, 'validation_failed'))
P('f', '/advisories/A1/exploited', dict(day=20, since='9'), expect=(422, 'validation_failed'))
P('f', '/advisories/A1/exploited', dict(day=20, since=True), expect=(422, 'validation_failed'))
P('f', '/advisories/A1/exploited', dict(day=20, since=None), expect=(422, 'validation_failed'))
st, j = P('f', '/advisories/A1/exploited', dict(day=20, since=9), expect=200)
eq('S8 exploited_day', j['advisory']['exploited_day'], 9)
P('f', '/advisories/A1/exploited', dict(day=20, since=10), expect=(409, 'already_exploited'))
eq('S8 as_of 10', [(e[5]) for e in exps('?as_of=10')], [True])
eq('S8 as_of 8', [(e[5]) for e in exps('?as_of=8')], [False])
eq('S8 known 19 as_of 10', [(e[5]) for e in exps('?as_of=10&known=19')], [False])
eq('S8 known 20 as_of 10', [(e[5]) for e in exps('?as_of=10&known=20')], [True])
eq('S8 risk as_of 10 (3*75*10)', summ('?as_of=10')['risk'], 2250)
# since == day and == published_day accepted
reset(); rel('libz', '1.0.0'); adv('A1', 'libz', VULN, 75, 5); adv('A2', 'libz', VULN, 75, 5)
P('f', '/advisories/A1/exploited', dict(day=5, since=5), expect=200)
P('f', '/advisories/A2/exploited', dict(day=7, since=5), expect=200)
reset(); rel('libz', '1.0.0'); adv('A1', 'libz', VULN, 75, 0)
P('f', '/advisories/A1/exploited', dict(day=9, since=0), expect=200)

# ---------------- S9 knowledge set
reset()
rel('libz', '1.0.0'); rel('libz', '1.2.0')
adv('A1', 'libz', VULN, 75, 1)
scan('d1', 5, [('libz', '1.0.0')])                       # A (day 5)
scan('d2', 9, [('libz', '1.0.0')])                       # B (day 9)
scan('d2', 6, [('libz', '1.2.0')])                       # C late (day 6), accepted after B
eq('S9 now', [e[:3] for e in exps()], [('d1', 'A1', 5), ('d2', 'A1', 9)])
eq('S9 as_of 6 no known', [e[:3] for e in exps('?as_of=6')], [('d1', 'A1', 5)])
eq('S9 as_of 6 known 6', [e[:3] for e in exps('?as_of=6&known=6')], [('d1', 'A1', 5)])
eq('S9 as_of 9 known 9 (d2: day6 safe, day9 vulnerable -> opened 9)', [e[:3] for e in exps('?as_of=9&known=9')], [('d1', 'A1', 5), ('d2', 'A1', 9)])
eq('S9 as_of 9 known 8 -> 422 (known > highest? no: highest 9)', G('/exposures?as_of=9&known=8')[0], 422)
eq('S9 as_of 6 known 8', [e[:3] for e in exps('?as_of=6&known=8')], [('d1', 'A1', 5)])
eq('S9 as_of 5 known 5', [e[:3] for e in exps('?as_of=5&known=5')], [('d1', 'A1', 5)])
# without C: d2 first scanned day 9 vulnerable -> opened 9 ; with C: scan day6 safe makes no exposure; same
# known with as_of: errors
eq('known without as_of', G('/exposures?known=5')[0], 422)
eq('known > highest', G('/exposures?as_of=5&known=10')[0], 422)
eq('known < as_of', G('/exposures?as_of=6&known=5')[0], 422)
eq('known float', G('/exposures?as_of=6&known=6.0')[0], 422)
eq('known text', G('/exposures?as_of=6&known=x')[0], 422)
eq('known = highest', G('/exposures?as_of=6&known=9')[0], 200)
eq('known = as_of', G('/exposures?as_of=6&known=6')[0], 200)
eq('summary known', summ('?as_of=6&known=6'), dict(day=6, open_exposures=1, overdue=0, exploited_open=0, risk=3 * 75))
eq('as_of > highest first (422)', G('/exposures?as_of=10&known=10')[0], 422)
eq('known on deployments ignored', G('/deployments/d1?as_of=6&known=3')[0], 200)
eq('known on deployments without as_of', G('/deployments/d1?known=3')[0], 200)

# ---------------- S10/S11 acceptance
reset()
rel('libz', '1.0.0'); rel('libz', '1.2.0')
adv('A1', 'libz', [R('1.0.0', '1.2.0')], 95, 1)      # 7 days
scan('d1', 3, [('libz', '1.0.0')])
P('f', '/releases', dict(package='zz', version='1.0.0', day=12), expect=201)
st, j = P('a', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=40, day=12), expect=201)
eq('S10 body', j, dict(acceptance=dict(deployment_id='d1', advisory_id='A1', **{'from': 12, 'until': 40})))
eq('S10 exposure', exps(), [('d1', 'A1', 3, 10, False, False, 40)])
eq('S10 summary: still open, weight 0, not overdue', summ(), dict(day=12, open_exposures=1, overdue=0, exploited_open=0, risk=0))
eq('S10 as_of 11 (before from)', exps('?as_of=11'), [('d1', 'A1', 3, 10, True, False, None)])
P('f', '/releases', dict(package='zz', version='1.1.0', day=30), expect=201)
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=60, day=30), expect=201)
eq('S10 two acceptances: highest until', exps()[0][6], 60)
eq('S10 as_of 20', exps('?as_of=20')[0][6], 40)
P('f', '/releases', dict(package='zz', version='1.2.0', day=41), expect=201)
eq('S10 day 41 still accepted by second', exps()[0][4:7], (False, False, 60))
P('f', '/releases', dict(package='zz', version='1.3.0', day=61), expect=201)
eq('S10 day 61 overdue and x5', (exps()[0][4], summ()['risk']), (True, 3 * 95 * 5))
# refusal orders
P(None, '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=70, day=61), expect=(401, 'unauthenticated'))
P('s', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=70, day=61), expect=(403, 'forbidden'))
P('f', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=70, day=61), expect=(403, 'forbidden'))
P('b', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=70, day=61), expect=(404, 'not_found'))
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=60, day=61), expect=(422, 'validation_failed'))
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=61, day=61, x=1), expect=(422, 'validation_failed'))
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=61, day=61), key='', expect=(422, 'validation_failed'))
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=61, day=60), expect=(409, 'stale_time'))
P('o', '/acceptances', dict(deployment_id='dX', advisory_id='A1', until=61, day=61), expect=(404, 'not_found'))
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='NOPE', until=61, day=61), expect=(409, 'not_exposed'))
P('o', '/acceptances', dict(deployment_id='d2', advisory_id='A1', until=61, day=61), expect=(409, 'not_exposed'))
# until == day accepted
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=61, day=61), expect=201)
# idempotent repeat
body = dict(deployment_id='d1', advisory_id='A1', until=62, day=62)
s1, j1 = P('o', '/acceptances', body, key='acc-r1', expect=201)
s2, j2 = P('o', '/acceptances', body, key='acc-r1')
eq('acceptance repeat', (s2, j2), (s1, j1))
P('o', '/acceptances', dict(body, until=63), key='acc-r1', expect=(409, 'idempotency_key_reuse'))
# closed exposure -> not exposed; refusal replays; reopen: new key 201
scan('d1', 63, [('libz', '1.2.0')])
s1, j1 = P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=70, day=63), key='acc-r2', expect=(409, 'not_exposed'))
scan('d1', 64, [('libz', '1.0.0')])
s2, j2 = P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=70, day=63), key='acc-r2')
eq('refusal repeated after reopened returns first answer', (s2, j2), (s1, j1))
eq('reopened exposure is a new exposure, accepted by pair? (until 62 < 64)', exps()[0][2:7], (64, 71, False, False, None))
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=70, day=64), expect=201)
eq('accepted again', exps()[0][6], 70)
# team reads
st, j = G('/exposures', 'a')
eq('team a sees accepted_until', [e['accepted_until'] for e in j['exposures']], [70])
st, j = G('/exposures', 'b')
eq('team b sees nothing', j['exposures'], [])

# ---------------- S12 rule 4 with accepted; S13 failed upgrade
reset([dict(deployment_id='d1', team_id='ta', criticality=3, windows=list(range(7)))])
rel('libz', '1.0.0'); rel('libz', '1.2.0')
adv('A1', 'libz', VULN, 95, 1)
scan('d1', 3, [('libz', '1.0.0')])
P('o', '/acceptances', dict(deployment_id='d1', advisory_id='A1', until=5, day=4), expect=201)
st, j = P('o', '/plans', dict(day=5, slots=5), expect=201)
print('S12 plan (accepted on plan day: empty or one upgrade both allowed):', j['plan']['upgrades'])
st, j = P('o', '/plans', dict(day=6, slots=5), expect=201)
eq('S12 after until the plan must close it', [(u['deployment_id'], u['package'], u['version']) for u in j['plan']['upgrades']], [('d1', 'libz', '1.2.0')])
scan('d1', 6, [('libz', '1.0.0')])      # fails: unchanged
eq('S13 exposure still open same opened_day', exps()[0][2], 3)
st, j = P('o', '/plans', dict(day=7, slots=5), expect=201)
eq('S13 plan proposes it again', [(u['package'], u['version']) for u in j['plan']['upgrades']], [('libz', '1.2.0')])

# ---------------- late scans window
reset()
rel('libz', '1.0.0')
P('f', '/releases', dict(package='zz', version='1.0.0', day=30), expect=201)
scan('d1', 16, [('libz', '1.0.0')], expect=200)       # 30-14
scan('d1', 15, [('libz', '1.0.0')], expect=(409, 'stale_time'))
scan('d1', 17, [], expect=200)
P('o', '/deployments/d1/changes', dict(day=29, criticality=4), expect=(409, 'stale_time'))
P('f', '/releases', dict(package='zz', version='2.0.0', day=29), expect=(409, 'stale_time'))
P('f', '/advisories', dict(advisory_id='AX', package='zz', ranges=VULN, severity=1, likelihood=1, day=29), expect=(409, 'stale_time'))
reset()   # highest < 14
rel('libz', '1.0.0', 5)
scan('d1', 0, [('libz', '1.0.0')])
# last_scan_day highest
scan('d1', 5, [('libz', '1.0.0')]); scan('d1', 2, [('libz', '1.0.0')])
eq('last_scan_day is the highest scan day', G('/deployments/d1')[1]['deployment']['last_scan_day'], 5)
big = 2 ** 53 + 5
st, j = P('f', '/releases', dict(package='zz', version='1.0.0', day=big))
print('huge day ->', st, str(j)[:100])

# ---------------- S16 same-day order; S18
reset()
rel('libz', '1.0.0'); rel('libz', '1.2.0')
adv('A1', 'libz', VULN, 75, 1)
scan('d1', 5, [('libz', '1.0.0')])
scan('d1', 7, [('libz', '1.2.0')])
scan('d1', 7, [('libz', '1.0.0')])
eq('S16 safe then vulnerable same day: new exposure opened 7', exps()[0][2], 7)
P('f', '/advisories/A1/amendments', dict(day=7, severity=95), expect=200)
P('f', '/advisories/A1/amendments', dict(day=7, severity=20), expect=200)
eq('S16 two amendments same day: last wins', exps()[0][3], 7 + 180)

# ---------------- amendment validation and order
reset()
rel('libz', '1.0.0'); adv('A1', 'libz', VULN, 75, 1)
for who, path, b, exp in [
    (None, '/advisories/A1/amendments', dict(day=2, severity=1), (401, 'unauthenticated')),
    ('o', '/advisories/A1/amendments', dict(day=2, severity=1), (403, 'forbidden')),
    ('s', '/advisories/A1/withdrawal', dict(day=2), (403, 'forbidden')),
    ('a', '/advisories/A1/amendments', dict(day=2, severity=1), (403, 'forbidden')),
    ('f', '/advisories/NOPE/amendments', {}, (404, 'not_found')),
    ('f', '/advisories/NOPE/withdrawal', dict(day=3), (404, 'not_found')),
    ('f', '/advisories/A1/amendments', dict(day=2), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(severity=2), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=-1, severity=2), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2.0, severity=2), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=True, severity=2), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, severity=101), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, severity=75.0), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, severity='75'), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, severity=-1), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, ranges=[]), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, ranges=[R('1.0.0', '1.1.0')] * 11), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, ranges=[R('1.0', '1.1.0')]), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, ranges=[dict(introduced='1.0.0')]), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, severity=5, likelihood=3), (422, 'validation_failed')),
    ('f', '/advisories/A1/amendments', dict(day=2, severity=5, package='x'), (422, 'validation_failed')),
    ('f', '/advisories/A1/withdrawal', dict(day=2, severity=5), (422, 'validation_failed')),
    ('f', '/advisories/A1/withdrawal', {}, (422, 'validation_failed')),
    ('f', '/advisories/A1/exploited', dict(day=2, since=3), (422, 'validation_failed')),
]:
    P(who, path, b, expect=exp)
P('f', '/advisories/A1/amendments', dict(day=2, severity=0), expect=200)
P('f', '/advisories/A1/amendments', dict(day=2, severity=100), expect=200)
P('f', '/advisories/A1/amendments', dict(day=2, ranges=[R(None, None)]), expect=200)
P('f', '/advisories/A1/amendments', dict(day=2, ranges=[R('1.0.0', '1.1.0')] * 10), expect=200)
# key checks: missing key 422 and key reuse
P('f', '/advisories/A1/amendments', dict(day=2, severity=5), key='', expect=(422, 'validation_failed'))
s1, j1 = P('f', '/advisories/A1/amendments', dict(day=3, severity=5), key='am1', expect=200)
s2, j2 = P('f', '/advisories/A1/amendments', dict(day=3, severity=5), key='am1')
eq('amend repeat identical', (s2, j2), (s1, j1))
P('f', '/advisories/A1/withdrawal', dict(day=3), key='am1', expect=(409, 'idempotency_key_reuse'))
P('f', '/advisories/A1/amendments', dict(day=1, severity=5), expect=(409, 'stale_time'))
st, j = G('/advisories/A1')
eq('record fields', sorted(j['advisory']), sorted(['advisory_id', 'ecosystem', 'package', 'ranges', 'severity', 'likelihood', 'published_day', 'exploited_day', 'amended_day', 'withdrawn_day']))
eq('amended_day', j['advisory']['amended_day'], 3)
st, j = P('f', '/advisories', dict(advisory_id='A9', package='libz', ranges=VULN, severity=1, likelihood=1, day=3), expect=201)
eq('new advisory carries amended_day/withdrawn_day null', (j['advisory']['amended_day'], j['advisory']['withdrawn_day']), (None, None))
print('edges5 done, failures:', bad[0])
sys.exit(1 if bad[0] else 0)
