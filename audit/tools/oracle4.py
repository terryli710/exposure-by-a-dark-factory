"""Auditor oracle for Exposure stage 4 (plain ecosystem, no requires): late scans, amendments,
withdrawals, flags with since, acceptances, as_of, known, repeats, restarts.

The model keeps only the list of accepted requests; every answer is worked out again from that list
(replay in (day, acceptance order), `known` = prefix before the first accepted request with day > known).
Written from the specification and rulings S1-S14 only.

usage: python oracle4.py --url http://127.0.0.1:18400 --seed 1 --steps 2000 [--restart-cmd 'docker restart auditor-s4'] [--restart-every 500]
"""
import argparse, json, random, re, subprocess, sys, time
import httpx
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from oracle3 import pv, in_range, sla, cmpv

BIG = 10 ** 9
PKGS = ['pa', 'pb', 'pc', 'pd']
VERS = ['1.%d.0' % i for i in range(0, 8)]


def vkey(v):
    return pv('plain', v)


class Model:
    def __init__(self, teams, deps):
        self.teams = teams            # team -> token
        self.deps = deps              # dep -> dict(team, crit, windows)
        self.log = []                 # accepted requests (day, kind, data)
        self.hi = 0
        self.released = set()
        self.advs = {}                # id -> dict (published info)
        self.plans = set()
        self.tokens = {}

    def accept(self, day, kind, data):
        self.log.append((day, kind, data))
        if day > self.hi:
            self.hi = day

    # ---- replay -----------------------------------------------------------------------
    def view(self, as_of, known=None):
        log = self.log
        if known is not None:
            cut = len(log)
            for i, (d, k, x) in enumerate(log):
                if d > known:
                    cut = i
                    break
            log = log[:cut]
        order = sorted(range(len(log)), key=lambda i: (log[i][0], i))
        runs = {d: {} for d in self.deps}
        last_scan = {d: None for d in self.deps}
        crit = {d: v['crit'] for d, v in self.deps.items()}
        wins = {d: list(v['windows']) for d, v in self.deps.items()}
        adv = {}
        holds = {}
        flags = {}
        accs = []
        def recompute(dep, aid):
            a = adv.get(aid)
            h = False
            if a and a['wd'] is None:
                v = runs[dep].get(a['pkg'])
                if v is not None and any(in_range('plain', v, r) for r in a['ranges']):
                    h = True
            return h
        def touch(dep, aid, day):
            h = recompute(dep, aid)
            if h and (dep, aid) not in holds:
                holds[(dep, aid)] = day
            elif not h and (dep, aid) in holds:
                del holds[(dep, aid)]
        bypkg = {}
        deps_with = {}
        for i in order:
            day, kind, x = log[i]
            if kind == 'flag':
                flags[x['aid']] = x['since'] if x['since'] is not None else day
                continue
            if kind == 'accept':
                accs.append((x['dep'], x['aid'], day, x['until']))
                continue
            if day > as_of:
                continue
            if kind == 'scan':
                dep = x['dep']
                old = runs[dep]
                runs[dep] = dict(x['packages'])
                last_scan[dep] = (day, i)
                for pk in set(old) | set(runs[dep]):
                    ws = deps_with.setdefault(pk, set())
                    if pk in runs[dep]:
                        ws.add(dep)
                    else:
                        ws.discard(dep)
                    for aid in bypkg.get(pk, ()):
                        touch(dep, aid, day)
            elif kind == 'publish':
                adv[x['aid']] = dict(pkg=x['pkg'], ranges=x['ranges'], sev=x['sev'], wd=None)
                bypkg.setdefault(x['pkg'], []).append(x['aid'])
                for dep in list(deps_with.get(x['pkg'], ())):
                    touch(dep, x['aid'], day)
            elif kind == 'amend':
                a = adv[x['aid']]
                if x.get('ranges') is not None:
                    a['ranges'] = x['ranges']
                if x.get('sev') is not None:
                    a['sev'] = x['sev']
                for dep in list(deps_with.get(a['pkg'], ())):
                    touch(dep, x['aid'], day)
            elif kind == 'withdraw':
                a = adv[x['aid']]
                a['wd'] = day
                for dep in list(deps_with.get(a['pkg'], ())):
                    touch(dep, x['aid'], day)
            elif kind == 'change':
                if x.get('crit') is not None:
                    crit[x['dep']] = x['crit']
                if x.get('windows') is not None:
                    wins[x['dep']] = x['windows']
        out = []
        for (dep, aid) in sorted(holds):
            opened = holds[(dep, aid)]
            a = adv[aid]
            fix_by = opened + sla(a['sev'])
            expl = aid in flags and flags[aid] <= as_of
            ups = [u for (d2, a2, fr, u) in accs if d2 == dep and a2 == aid and fr <= as_of <= u]
            acc = max(ups) if ups else None
            overdue = as_of > fix_by and acc is None
            w = 0 if acc is not None else crit[dep] * a['sev'] * (10 if expl else 1) * (5 if as_of > fix_by else 1)
            out.append(dict(deployment_id=dep, advisory_id=aid, ecosystem='plain', package=a['pkg'],
                            version=runs[dep][a['pkg']], opened_day=opened, fix_by=fix_by, exploited=expl,
                            overdue=overdue, accepted_until=acc, _w=w, _crit=crit[dep]))
        summ = dict(day=as_of, open_exposures=len(out), overdue=sum(1 for e in out if e['overdue']),
                    exploited_open=sum(1 for e in out if e['exploited']), risk=sum(e['_w'] for e in out))
        return out, summ, runs, last_scan, wins, crit

    def advisory_record(self, aid):
        """the record as of now (all accepted requests)"""
        base = self.advs[aid]
        r = dict(advisory_id=aid, ecosystem='plain', package=base['pkg'], ranges=base['ranges0'], severity=base['sev0'],
                 likelihood=base['lik'], published_day=base['pub'], exploited_day=None, amended_day=None, withdrawn_day=None)
        for (day, kind, x) in sorted(((d, k, x) for d, k, x in self.log), key=lambda t: 0):  # accepted order
            pass
        for (day, kind, x) in self.log:
            if kind == 'amend' and x['aid'] == aid:
                if x.get('ranges') is not None:
                    r['ranges'] = x['ranges']
                if x.get('sev') is not None:
                    r['severity'] = x['sev']
                r['amended_day'] = day
            elif kind == 'withdraw' and x['aid'] == aid:
                r['withdrawn_day'] = day
            elif kind == 'flag' and x['aid'] == aid:
                r['exploited_day'] = x['since'] if x['since'] is not None else day
        return r


class Fail(Exception):
    pass


class Runner:
    def __init__(self, a):
        self.a = a
        self.rng = random.Random(a.seed)
        self.h = httpx.Client(base_url=a.url, timeout=10)
        self.n = 0
        self.keys = []     # (caller, path, body, key, status, resp)
        self.stat = {}
        self.hist = []
        self.nreq = 0

    # --- transport ---
    def call(self, method, path, tok=None, body=None, key=None):
        hd = {}
        if tok is not None:
            hd['Authorization'] = 'Bearer ' + tok
        if key is not None:
            hd['Idempotency-Key'] = key
        t = time.time()
        r = self.h.request(method, path, headers=hd, **({'json': body} if body is not None else {}))
        dt = time.time() - t
        self.nreq += 1
        if dt > 0.5:
            print('NOTE slow %.2fs %s %s' % (dt, method, path))
        try:
            j = r.json() if r.content else None
        except Exception:
            j = {'_raw': r.text[:200]}
        self.hist.append((method, path, body, key, r.status_code, j))
        self.hist = self.hist[-12:]
        return r.status_code, j

    def fail(self, what, exp, got):
        print('MISMATCH', what)
        print('  expected', json.dumps(exp)[:900])
        print('  got     ', json.dumps(got)[:900])
        for x in self.hist[-8:]:
            print('   ', json.dumps(x)[:300])
        print('  lastk', json.dumps(getattr(self, 'lastk', None))[:600])
        sys.exit(1)

    def setup(self):
        rng = self.rng
        teams = {'t%d' % i: 'tok-t%d' % i for i in range(3)}
        deps = {}
        for i in range(10):
            deps['d%02d' % i] = dict(team='t%d' % (i % 3), crit=rng.randint(1, 5), windows=sorted(rng.sample(range(7), rng.randint(1, 7))))
        self.tok = dict(feed='tk-feed', scanner='tk-scan', ops='tk-ops')
        body = dict(teams=[dict(team_id=t, token=k) for t, k in teams.items()],
                    deployments=[dict(deployment_id=d, team_id=v['team'], criticality=v['crit'], windows=v['windows']) for d, v in deps.items()],
                    feed_token=self.tok['feed'], scanner_token=self.tok['scanner'], ops_token=self.tok['ops'])
        st, _ = self.call('POST', '/_test/reset', body=body)
        assert st == 204, st
        self.m = Model(teams, deps)
        self.team_tok = teams

    # --- helpers ---
    def tk(self, caller):
        return self.tok[caller] if caller in self.tok else self.team_tok[caller]

    def post(self, caller, path, body, key=None, expect=None):
        """send, remember; returns (status, resp)"""
        if key is None:
            self.n += 1
            key = 'key-%d' % self.n
        st, j = self.call('POST', path, self.tk(caller), body, key)
        self.keys.append((caller, path, body, key, st, j))
        return st, j

    def code(self, st, j):
        return (st, j['error']['code']) if isinstance(j, dict) and 'error' in j else (st, None)

    def check(self, what, st, j, exp_status, exp_body=None, alt=()):
        """exp_status int or (status, code); alt = more acceptable (status, code)"""
        got = self.code(st, j)
        oks = [exp_status] + list(alt)
        for e in oks:
            if isinstance(e, tuple):
                if got == e:
                    return True
            else:
                if st == e and (got[1] is None):
                    if exp_body is not None and j != exp_body:
                        self.fail(what + ' body', exp_body, j)
                    return True
        self.fail(what, exp_status if not alt else [exp_status] + list(alt), [st, j])

    # --- request generation ---
    def day_now(self, bump=0.25):
        bump = bump * 0.4
        m = self.m
        if self.rng.random() < bump:
            return m.hi + self.rng.randint(1, 4)
        return m.hi

    def rand_ranges(self):
        n = self.rng.choice([1, 1, 1, 2, 3])
        out = []
        for _ in range(n):
            while True:
                lo = self.rng.choice([None] + VERS)
                hi = self.rng.choice([None] + VERS)
                if lo is not None and hi is not None and not cmpv('plain', lo, hi) < 0:
                    continue
                break
            out.append(dict(introduced=lo, fixed=hi))
        return out

    def step(self):
        rng = self.rng
        m = self.m
        r = rng.random()
        if r < 0.10:
            return self.s_release()
        if r < 0.20:
            return self.s_publish()
        if r < 0.28:
            return self.s_amend()
        if r < 0.29 + 0.01 * (self.a.seed % 3):
            return self.s_withdraw()
        if r < 0.38:
            return self.s_flag()
        if r < 0.62:
            return self.s_scan()
        if r < 0.70:
            return self.s_accept()
        if r < 0.74:
            return self.s_change()
        if r < 0.78:
            return self.s_plan()
        if r < 0.86:
            return self.s_replay()
        return self.s_reads()

    def s_release(self):
        pk = self.rng.choice(PKGS)
        v = self.rng.choice(VERS)
        day = self.day_now(0.3)
        st, j = self.post('feed', '/releases', dict(package=pk, version=v, day=day))
        if (pk, v) in self.m.released:
            self.check('release dup', st, j, (409, 'already_released'))
        else:
            self.check('release', st, j, 201, dict(release=dict(ecosystem='plain', package=pk, version=v, day=day, requires=[])))
            self.m.released.add((pk, v))
            self.m.accept(day, 'release', None)

    def s_publish(self):
        rng = self.rng
        m = self.m
        aid = 'A%d' % rng.randint(1, 60)
        pk = rng.choice(PKGS)
        rg = self.rand_ranges()
        sev = rng.choice([0, 39, 40, 69, 70, 89, 90, 100, rng.randint(0, 100)])
        day = self.day_now(0.4)
        body = dict(advisory_id=aid, package=pk, ranges=rg, severity=sev, likelihood=rng.randint(0, 1000), day=day)
        st, j = self.post('feed', '/advisories', body)
        if aid in m.advs:
            self.check('publish dup', st, j, (409, 'already_exists'))
            return
        rec = dict(advisory_id=aid, ecosystem='plain', package=pk, ranges=rg, severity=sev, likelihood=body['likelihood'],
                   published_day=day, exploited_day=None, amended_day=None, withdrawn_day=None)
        self.check('publish', st, j, 201, dict(advisory=rec))
        m.advs[aid] = dict(pkg=pk, ranges0=rg, sev0=sev, lik=body['likelihood'], pub=day)
        m.accept(day, 'publish', dict(aid=aid, pkg=pk, ranges=rg, sev=sev))

    def s_amend(self):
        rng = self.rng
        m = self.m
        aid = rng.choice(list(m.advs) + ['NOPE'] * 1) if m.advs else 'NOPE'
        day = self.day_now(0.4)
        body = dict(day=day)
        if rng.random() < 0.7:
            body['ranges'] = self.rand_ranges()
        if rng.random() < 0.6 or 'ranges' not in body:
            body['severity'] = rng.choice([0, 39, 40, 69, 70, 89, 90, 100, rng.randint(0, 100)])
        st, j = self.post('feed', '/advisories/%s/amendments' % aid, body)
        if aid not in m.advs:
            return self.check('amend unknown', st, j, (404, 'not_found'))
        if day < m.hi:
            return self.check('amend stale', st, j, (409, 'stale_time'))
        rec0 = m.advisory_record(aid)
        if rec0['withdrawn_day'] is not None:
            return self.check('amend withdrawn', st, j, (409, 'withdrawn'))
        rec = dict(rec0)
        if 'ranges' in body:
            rec['ranges'] = body['ranges']
        if 'severity' in body:
            rec['severity'] = body['severity']
        rec['amended_day'] = day
        self.check('amend', st, j, 200, dict(advisory=rec))
        m.accept(day, 'amend', dict(aid=aid, ranges=body.get('ranges'), sev=body.get('severity')))

    def s_withdraw(self):
        rng = self.rng
        m = self.m
        aid = rng.choice(list(m.advs)) if m.advs else 'NOPE'
        day = self.day_now(0.4)
        st, j = self.post('feed', '/advisories/%s/withdrawal' % aid, dict(day=day))
        if aid not in m.advs:
            return self.check('withdraw unknown', st, j, (404, 'not_found'))
        if day < m.hi:
            return self.check('withdraw stale', st, j, (409, 'stale_time'))
        rec = m.advisory_record(aid)
        if rec['withdrawn_day'] is not None:
            return self.check('withdraw twice', st, j, (409, 'withdrawn'))
        rec['withdrawn_day'] = day
        self.check('withdraw', st, j, 200, dict(advisory=rec))
        m.accept(day, 'withdraw', dict(aid=aid))

    def s_flag(self):
        rng = self.rng
        m = self.m
        aid = rng.choice(list(m.advs)) if m.advs else 'NOPE'
        day = self.day_now(0.4)
        body = dict(day=day)
        since = None
        rr = rng.random()
        if rr < 0.6:
            pub = m.advs[aid]['pub'] if aid in m.advs else 0
            since = rng.choice([day, pub, max(0, pub - 1), rng.randint(0, day), 0])
            body['since'] = since
        elif rr < 0.7:
            body['since'] = day + 1       # 422
        st, j = self.post('feed', '/advisories/%s/exploited' % aid, body)
        if aid not in m.advs:
            return self.check('flag unknown', st, j, (404, 'not_found'))
        if 'since' in body and body['since'] > day:
            return self.check('flag since>day', st, j, (422, 'validation_failed'))
        if day < m.hi:
            return self.check('flag stale', st, j, (409, 'stale_time'))
        rec = m.advisory_record(aid)
        errs = []
        if rec['withdrawn_day'] is not None:
            errs.append((409, 'withdrawn'))
        if rec['exploited_day'] is not None:
            errs.append((409, 'already_exploited'))
        if since is not None and since < rec['published_day']:
            errs.append((409, 'before_publication'))
        if errs:
            return self.check('flag refused', st, j, errs[0], alt=errs[1:])
        rec['exploited_day'] = since if since is not None else day
        self.check('flag', st, j, 200, dict(advisory=rec))
        m.accept(day, 'flag', dict(aid=aid, since=since))

    def pkgs_for_scan(self, dep):
        rng = self.rng
        m = self.m
        runs = m.view(BIG)[2][dep]
        have = sorted(m.released)
        if not have:
            return None
        out = {}
        if runs and rng.random() < 0.3:
            out = dict(runs)             # unchanged scan
            return out
        for pk in PKGS:
            if rng.random() < 0.6:
                vs = [v for (p, v) in have if p == pk]
                if vs:
                    out[pk] = rng.choice(vs)
        return out

    def s_scan(self):
        rng = self.rng
        m = self.m
        dep = rng.choice(list(m.deps))
        pk = self.pkgs_for_scan(dep)
        if pk is None:
            return
        rr = rng.random()
        if rr < 0.35:
            day = m.hi - rng.choice([1, 2, 5, 13, 14, 14, 15, 16, 20])
            day = max(day, 0) if m.hi > 0 else 0
        else:
            day = self.day_now(0.3)
        body = dict(day=day, packages=[dict(package=p, version=v) for p, v in sorted(pk.items())])
        if rng.random() < 0.05:
            body['packages'].append(dict(package='pz', version='9.9.9'))
        st, j = self.post('scanner', '/deployments/%s/scans' % dep, body)
        if day < m.hi - 14:
            return self.check('scan stale', st, j, (409, 'stale_time'))
        if any((p['package'], p['version']) not in m.released for p in body['packages']):
            return self.check('scan unknown release', st, j, (409, 'unknown_release'))
        # record: depends on the *current* run (last in moment order) over all requests
        m.accept(day, 'scan', dict(dep=dep, packages=pk))
        runs_now = m.view(BIG)[2][dep]
        last = m.view(BIG)[3][dep]
        recd = dict(deployment_id=dep, team_id=m.deps[dep]['team'], criticality=m.view(BIG)[5][dep], windows=m.view(BIG)[4][dep],
                    packages=[dict(ecosystem='plain', package=p, version=v) for p, v in sorted(runs_now.items())], last_scan_day=last[0])
        self.check('scan', st, j, 200, dict(deployment=recd))

    def s_change(self):
        rng = self.rng
        m = self.m
        dep = rng.choice(list(m.deps))
        day = self.day_now(0.3)
        body = dict(day=day)
        c = None
        w = None
        if rng.random() < 0.6:
            c = rng.randint(1, 5)
            body['criticality'] = c
        if rng.random() < 0.6 or c is None:
            w = sorted(rng.sample(range(7), rng.randint(1, 7)))
            body['windows'] = w
        st, j = self.post('ops', '/deployments/%s/changes' % dep, body)
        if day < m.hi:
            return self.check('change stale', st, j, (409, 'stale_time'))
        m.accept(day, 'change', dict(dep=dep, crit=c, windows=w))
        v = m.view(BIG)
        recd = dict(deployment_id=dep, team_id=m.deps[dep]['team'], criticality=v[5][dep], windows=v[4][dep],
                    packages=[dict(ecosystem='plain', package=p, version=ver) for p, ver in sorted(v[2][dep].items())],
                    last_scan_day=v[3][dep][0] if v[3][dep] else None)
        self.check('change', st, j, 200, dict(deployment=recd))

    def s_accept(self):
        rng = self.rng
        m = self.m
        exps = m.view(BIG)[0]
        day = self.day_now(0.3)
        if exps and rng.random() < 0.8:
            e = rng.choice(exps)
            dep, aid = e['deployment_id'], e['advisory_id']
        else:
            dep = rng.choice(list(m.deps) + ['dzz'])
            aid = rng.choice(list(m.advs) + ['NOPE']) if m.advs else 'NOPE'
        until = day + rng.choice([0, 0, 1, 3, 10, 40])
        body = dict(deployment_id=dep, advisory_id=aid, until=until, day=day)
        if rng.random() < 0.06 and day > 0:
            body['until'] = day - 1
        caller = 'ops'
        team_of = m.deps.get(dep, {}).get('team')
        if team_of and rng.random() < 0.6:
            caller = rng.choice(['t0', 't1', 't2'])
        st, j = self.post(caller, '/acceptances', body)
        if body['until'] < day:
            return self.check('accept until<day', st, j, (422, 'validation_failed'))
        if day < m.hi:
            return self.check('accept stale', st, j, (409, 'stale_time'))
        if dep not in m.deps or (caller != 'ops' and m.deps[dep]['team'] != caller):
            return self.check('accept 404', st, j, (404, 'not_found'))
        if (dep, aid) not in [(e['deployment_id'], e['advisory_id']) for e in exps]:
            return self.check('accept not_exposed', st, j, (409, 'not_exposed'))
        self.check('accept', st, j, 201, dict(acceptance={'deployment_id': dep, 'advisory_id': aid, 'from': day, 'until': body['until']}))
        m.accept(day, 'accept', dict(dep=dep, aid=aid, until=body['until']))

    def s_plan(self):
        rng = self.rng
        m = self.m
        day = self.day_now(0.5)
        slots = rng.choice([0, 1, 2, 3, 5, 8, 30])
        st, j = self.post('ops', '/plans', dict(day=day, slots=slots))
        if day < m.hi:
            return self.check('plan stale', st, j, (409, 'stale_time'))
        if day in m.plans:
            return self.check('plan dup', st, j, (409, 'already_planned'))
        self.check('plan', st, j, 201)
        p = j['plan']
        m.plans.add(day)
        m.accept(day, 'plan', None)
        ups = p['upgrades']
        if p['day'] != day or p['slots'] != slots:
            self.fail('plan echo', dict(day=day, slots=slots), p)
        v = m.view(BIG)
        runs, wins = v[2], v[4]
        seen = set()
        if len(ups) > slots:
            self.fail('plan too many', slots, ups)
        for u in ups:
            dep, pk, ver = u['deployment_id'], u['package'], u['version']
            if (dep, pk) in seen:
                self.fail('plan dup upgrade', None, ups)
            seen.add((dep, pk))
            if day % 7 not in wins[dep]:
                self.fail('plan outside window', wins[dep], u)
            cur = runs[dep].get(pk)
            if cur is None or (pk, ver) not in m.released or not cmpv('plain', cur, ver) < 0:
                self.fail('plan upgrade not allowed', runs[dep], u)
        if len(ups) < slots:
            # rule 4: no further upgrade allowed closes an open exposure that is not accepted on the plan's day
            for e in v[0]:
                if e['accepted_until'] is not None:
                    pass
                dep, aid = e['deployment_id'], e['advisory_id']
                acc = [1 for (d, k, x) in m.log if k == 'accept' and x['dep'] == dep and x['aid'] == aid and d <= day <= x['until']]
                if acc or day % 7 not in wins[dep]:
                    continue
                pk = e['package']
                if (dep, pk) in seen:
                    continue
                rg = self.cur_ranges(aid)
                for (p2, ver) in m.released:
                    if p2 == pk and cmpv('plain', e['version'], ver) < 0 and not any(in_range('plain', ver, r) for r in rg):
                        self.fail('plan rule 4 (fewer than slots, but %s/%s could close with %s)' % (dep, aid, ver), None, p)
        # carry out: some succeed, some fail
        bydep = {}
        for u in ups:
            bydep.setdefault(u['deployment_id'], []).append(u)
        for dep, us in sorted(bydep.items()):
            new = dict(runs[dep])
            for u in us:
                if rng.random() < 0.7:
                    new[u['package']] = u['version']
            pk = new
            body = dict(day=day, packages=[dict(package=p2, version=v2) for p2, v2 in sorted(pk.items())])
            st, j = self.post('scanner', '/deployments/%s/scans' % dep, body)
            self.check('carry-out scan', st, j, 200)
            m.accept(day, 'scan', dict(dep=dep, packages=pk))

    def cur_ranges(self, aid):
        return self.m.advisory_record(aid)['ranges']

    def s_replay(self):
        if not self.keys:
            return
        rng = self.rng
        k = rng.choice(self.keys)
        caller, path, body, key, st0, j0 = k
        self.lastk = k
        if rng.random() < 0.15 and st0 in (200, 201, 409):
            # same key, different body
            b2 = dict(body)
            b2['day'] = b2.get('day', 0) + 1
            if 'until' in b2:
                b2['until'] += 1
            st, j = self.call('POST', path, self.tk(caller), b2, key)
            self.check('key reuse', st, j, (409, 'idempotency_key_reuse'))
            return
        st, j = self.call('POST', path, self.tk(caller), body, key)
        if (st, j) != (st0, j0):
            self.fail('replay', [st0, j0], [st, j])

    # --- reads ---
    def get(self, path, caller='ops'):
        return self.call('GET', path, self.tk(caller))

    def exp_exposures(self, as_of, known, team=None, dep=None, limit=100):
        out, summ = self.m.view(as_of, known)[:2]
        rows = []
        for e in out:
            if team and self.m.deps[e['deployment_id']]['team'] != team:
                continue
            if dep and e['deployment_id'] != dep:
                continue
            rows.append({k: v for k, v in e.items() if not k.startswith('_')})
        return rows, summ

    def s_reads(self):
        rng = self.rng
        m = self.m
        hi = m.hi
        asof = rng.randint(0, hi) if rng.random() < 0.7 else hi
        q = ''
        known = None
        r = rng.random()
        if r < 0.45:
            known = rng.randint(asof, hi)
            q = '?as_of=%d&known=%d' % (asof, known)
        elif r < 0.8:
            q = '?as_of=%d' % asof
        else:
            asof = hi
        team = None
        caller = 'ops'
        if rng.random() < 0.3:
            team = rng.choice(['t0', 't1', 't2'])
            caller = team
        rows, summ = self.exp_exposures(asof, known, team)
        st, j = self.get('/exposures' + (q + '&limit=500' if q else '?limit=500'), caller)
        got = j.get('exposures') if st == 200 and isinstance(j, dict) else None
        if st != 200:
            self.fail('GET exposures %s' % q, 200, [st, j])
        gg = []
        for e in got:
            e2 = dict(e)
            if e2.pop('via', None) != [e['package']]:
                self.fail('via of plain exposure', [e['package']], e.get('via'))
            gg.append(e2)
        if gg != rows or j.get('has_more') not in (False,):
            ks = {(e['deployment_id'], e['advisory_id']): e for e in rows}
            kg = {(e['deployment_id'], e['advisory_id']): e for e in gg}
            for kk in sorted(set(ks) | set(kg)):
                if ks.get(kk) != kg.get(kk):
                    print('DIFF row', kk, '\n   expected', ks.get(kk), '\n   got     ', kg.get(kk))
            self.fail('GET exposures %s as %s' % (q, caller), dict(exposures=rows), dict(exposures=gg, has_more=j.get('has_more')))
        if caller == 'ops':
            st, j = self.get('/summary' + q)
            if (st, j) != (200, summ):
                self.fail('GET summary %s' % q, summ, [st, j])
        # bad reads
        rr = rng.random()
        if rr < 0.15:
            st, j = self.get('/exposures?known=%d' % hi)
            self.check('known w/o as_of', st, j, (422, 'validation_failed'))
        elif rr < 0.3:
            st, j = self.get('/exposures?as_of=%d&known=%d' % (hi, hi + 1))
            self.check('known>hi', st, j, (422, 'validation_failed'))
        elif rr < 0.4 and hi > 0:
            a2 = rng.randint(1, hi)
            st, j = self.get('/summary?as_of=%d&known=%d' % (a2, a2 - 1))
            self.check('known<as_of', st, j, (422, 'validation_failed'))
        # advisory + deployment reads
        if m.advs and rng.random() < 0.5:
            aid = rng.choice(list(m.advs))
            st, j = self.get('/advisories/' + aid)
            exp = dict(advisory=m.advisory_record(aid))
            if (st, j) != (200, exp):
                self.fail('GET advisory', exp, [st, j])
        if rng.random() < 0.5:
            dep = rng.choice(list(m.deps))
            a2 = rng.choice([None, rng.randint(0, hi)])
            v = m.view(a2 if a2 is not None else BIG)
            exp = dict(deployment=dict(deployment_id=dep, team_id=m.deps[dep]['team'], criticality=v[5][dep], windows=v[4][dep],
                                       packages=[dict(ecosystem='plain', package=p, version=ver) for p, ver in sorted(v[2][dep].items())],
                                       last_scan_day=v[3][dep][0] if v[3][dep] else None))
            st, j = self.get('/deployments/%s%s' % (dep, '' if a2 is None else '?as_of=%d' % a2))
            if (st, j) != (200, exp):
                self.fail('GET deployment as_of=%s' % a2, exp, [st, j])

    def restart(self):
        subprocess.run(self.a.restart_cmd, shell=True, check=True, capture_output=True)
        for _ in range(60):
            try:
                if self.h.get('/health').status_code == 200:
                    return
            except Exception:
                pass
            time.sleep(1)
        print('service did not come back')
        sys.exit(2)

    def run(self):
        self.setup()
        # seed some releases
        for i in range(self.a.steps):
            self.step()
            if self.a.restart_cmd and self.a.restart_every and i and i % self.a.restart_every == 0:
                self.restart()
                self.s_reads()
        # final: full compare after one more restart
        if self.a.restart_cmd:
            self.restart()
        for _ in range(6):
            self.s_reads()
        import collections
        print('OK steps=%d requests=%d accepted=%d hi=%d advisories=%d' % (self.a.steps, self.nreq, len(self.m.log), self.m.hi, len(self.m.advs)), dict(collections.Counter(k for _, k, _ in self.m.log)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default='http://127.0.0.1:18400')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--steps', type=int, default=1500)
    ap.add_argument('--restart-cmd', default=None)
    ap.add_argument('--restart-every', type=int, default=0)
    a = ap.parse_args()
    Runner(a).run()
