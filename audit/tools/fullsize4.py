"""Stage-4 full-size comparison (plain ecosystem): 20 teams, 300 deployments, 100 packages, 3000 releases,
600 advisories, 30 packages per deployment, 180 days, with late scans, amendments, withdrawals, flags with since,
acceptances and plans carried out (some upgrades fail).  Every response is compared with the oracle4 model;
full exposure lists (paged), summaries and deployments are compared at checkpoints, including `as_of` and `known`.
usage: fullsize4.py --url URL --seed N [--restart-cmd CMD]"""
import sys, os, time, random, argparse, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle4 as O
from oracle3 import pv, in_range, sla, cmpv

NP, NV = 100, 30
PK = ['p%03d' % i for i in range(NP)]
VS = ['1.%d.0' % i for i in range(NV)]


class Full(O.Runner):
    def __init__(self, a):
        super().__init__(a)
        self.lat = {}

    def call(self, method, path, tok=None, body=None, key=None):
        t = time.time()
        r = super().call(method, path, tok, body, key)
        dt = time.time() - t
        k = method + ' ' + '/'.join(path.split('?')[0].split('/')[:2])
        if dt > self.lat.get(k, (0,))[0]:
            self.lat[k] = (dt, path[:80])
        return r

    def setup(self):
        rng = self.rng
        teams = {'t%02d' % i: 'tok-t%02d' % i for i in range(20)}
        deps = {}
        for i in range(300):
            deps['d%03d' % i] = dict(team='t%02d' % (i % 20), crit=rng.randint(1, 5), windows=sorted(rng.sample(range(7), rng.randint(2, 5))))
        self.tok = dict(feed='tk-feed', scanner='tk-scan', ops='tk-ops')
        body = dict(teams=[dict(team_id=t, token=k) for t, k in teams.items()],
                    deployments=[dict(deployment_id=d, team_id=v['team'], criticality=v['crit'], windows=v['windows']) for d, v in deps.items()],
                    feed_token=self.tok['feed'], scanner_token=self.tok['scanner'], ops_token=self.tok['ops'])
        st, _ = self.call('POST', '/_test/reset', body=body)
        assert st == 204, st
        self.m = O.Model(teams, deps)
        self.team_tok = teams
        # cheap "now" state
        self.cur = {d: (-1, -1, {}) for d in deps}     # best scan (day, idx, packages)
        self.advs = {}                                # aid -> dict
        self.bypkg = {}
        self.acc = {}                                 # (dep, aid) -> [(from, until)]
        self.rel = {p: [] for p in PK}
        self.idx = 0

    # ----- cheap now-state -----
    def runs(self, dep):
        return self.cur[dep][2]

    def holds_dep(self, dep):
        out = []
        for pk, ver in self.runs(dep).items():
            for aid in self.bypkg.get(pk, ()):
                a = self.advs[aid]
                if a['wd'] is None and any(in_range('plain', ver, r) for r in a['ranges']):
                    out.append((aid, pk, ver))
        return out

    def accepted_on(self, dep, aid, day):
        return any(f <= day <= u for f, u in self.acc.get((dep, aid), ()))

    def accept_req(self, day, kind, data):
        self.m.accept(day, kind, data)
        self.idx += 1
        if kind == 'scan':
            d = data['dep']
            if (day, self.idx) > self.cur[d][:2]:
                self.cur[d] = (day, self.idx, dict(data['packages']))

    def scan(self, dep, day, pk):
        body = dict(day=day, packages=[dict(package=p, version=v) for p, v in sorted(pk.items())])
        st, j = self.post('scanner', '/deployments/%s/scans' % dep, body)
        if day < self.m.hi - 14:
            self.check('scan stale', st, j, (409, 'stale_time'))
            return False
        self.accept_req(day, 'scan', dict(dep=dep, packages=pk))
        if st != 200 or j['deployment']['deployment_id'] != dep:
            self.fail('scan', 200, [st, j])
        d = j['deployment']
        if d['packages'] != [dict(ecosystem='plain', package=p, version=v) for p, v in sorted(self.runs(dep).items())]:
            self.fail('scan answer packages (what the deployment runs after the scan)', sorted(self.runs(dep).items())[:4], d['packages'][:4])
        hi_scan = max([x[0] for x in [(dd, k, xx) for dd, k, xx in self.m.log if k == 'scan' and xx['dep'] == dep]] or [None]) if False else None
        return True

    def load(self):
        rng = self.rng
        for p in PK:
            for v in VS:
                st, j = self.post('feed', '/releases', dict(package=p, version=v, day=0))
                self.check('release', st, j, 201)
                self.m.released.add((p, v))
                self.accept_req(0, 'release', None)
        print('releases', len(self.m.released))

    def ranges(self):
        rng = self.rng
        out = []
        for _ in range(rng.choice([1, 1, 2, 3])):
            a = rng.randint(0, NV - 2)
            b = rng.randint(a + 1, min(NV, a + 12))
            lo = None if rng.random() < 0.15 else VS[a]
            hi = None if (rng.random() < 0.1) else (VS[b] if b < NV else '1.%d.0' % b)
            if lo is not None and hi is not None and not cmpv('plain', lo, hi) < 0:
                continue
            out.append(dict(introduced=lo, fixed=hi))
        return out or [dict(introduced=None, fixed=VS[5])]

    def publish(self, day):
        rng = self.rng
        aid = 'A%03d' % len(self.advs)
        pk = rng.choice(PK)
        rg = self.ranges()
        sev = rng.randint(0, 100)
        body = dict(advisory_id=aid, package=pk, ranges=rg, severity=sev, likelihood=rng.randint(0, 1000), day=day)
        st, j = self.post('feed', '/advisories', body)
        rec = dict(advisory_id=aid, ecosystem='plain', package=pk, ranges=rg, severity=sev, likelihood=body['likelihood'],
                   published_day=day, exploited_day=None, amended_day=None, withdrawn_day=None)
        self.check('publish', st, j, 201, dict(advisory=rec))
        self.m.advs[aid] = dict(pkg=pk, ranges0=rg, sev0=sev, lik=body['likelihood'], pub=day)
        self.advs[aid] = dict(pkg=pk, ranges=rg, sev=sev, wd=None, pub=day, ex=None)
        self.bypkg.setdefault(pk, []).append(aid)
        self.accept_req(day, 'publish', dict(aid=aid, pkg=pk, ranges=rg, sev=sev))

    def live(self):
        return [a for a, v in self.advs.items() if v['wd'] is None]

    def amend(self, day):
        rng = self.rng
        L = self.live()
        if not L:
            return
        aid = rng.choice(L)
        body = dict(day=day)
        if rng.random() < 0.6:
            body['ranges'] = self.ranges()
        if rng.random() < 0.7 or 'ranges' not in body:
            body['severity'] = rng.randint(0, 100)
        st, j = self.post('feed', '/advisories/%s/amendments' % aid, body)
        rec = self.m.advisory_record(aid)
        if 'ranges' in body:
            rec['ranges'] = body['ranges']
        if 'severity' in body:
            rec['severity'] = body['severity']
        rec['amended_day'] = day
        self.check('amend', st, j, 200, dict(advisory=rec))
        a = self.advs[aid]
        if 'ranges' in body:
            a['ranges'] = body['ranges']
        if 'severity' in body:
            a['sev'] = body['severity']
        self.accept_req(day, 'amend', dict(aid=aid, ranges=body.get('ranges'), sev=body.get('severity')))

    def withdraw(self, day):
        L = self.live()
        if not L:
            return
        aid = self.rng.choice(L)
        st, j = self.post('feed', '/advisories/%s/withdrawal' % aid, dict(day=day))
        rec = self.m.advisory_record(aid)
        rec['withdrawn_day'] = day
        self.check('withdraw', st, j, 200, dict(advisory=rec))
        self.advs[aid]['wd'] = day
        self.accept_req(day, 'withdraw', dict(aid=aid))
        # amend of withdrawn
        st, j = self.post('feed', '/advisories/%s/amendments' % aid, dict(day=day, severity=5))
        self.check('amend withdrawn', st, j, (409, 'withdrawn'))

    def flag(self, day):
        rng = self.rng
        L = [a for a in self.live() if self.advs[a]['ex'] is None]
        if not L:
            return
        aid = rng.choice(L)
        pub = self.advs[aid]['pub']
        since = rng.randint(pub, day)
        st, j = self.post('feed', '/advisories/%s/exploited' % aid, dict(day=day, since=since))
        rec = self.m.advisory_record(aid)
        rec['exploited_day'] = since
        self.check('flag', st, j, 200, dict(advisory=rec))
        self.advs[aid]['ex'] = since
        self.accept_req(day, 'flag', dict(aid=aid, since=since))

    def accept_some(self, day):
        rng = self.rng
        for _ in range(3):
            dep = rng.choice(list(self.m.deps))
            h = self.holds_dep(dep)
            if not h:
                continue
            aid = rng.choice(h)[0]
            until = day + rng.choice([0, 2, 10, 60])
            st, j = self.post('ops', '/acceptances', dict(deployment_id=dep, advisory_id=aid, until=until, day=day))
            self.check('accept', st, j, 201, dict(acceptance={'deployment_id': dep, 'advisory_id': aid, 'from': day, 'until': until}))
            self.acc.setdefault((dep, aid), []).append((day, until))
            self.accept_req(day, 'accept', dict(dep=dep, aid=aid, until=until))
        # not exposed
        dep = rng.choice(list(self.m.deps))
        h = set(a for a, _, _ in self.holds_dep(dep))
        for aid in self.advs:
            if aid not in h:
                st, j = self.post('ops', '/acceptances', dict(deployment_id=dep, advisory_id=aid, until=day + 3, day=day))
                self.check('not_exposed', st, j, (409, 'not_exposed'))
                break

    def late_scans(self, day):
        rng = self.rng
        for dep in rng.sample(list(self.m.deps), 24):
            run = dict(self.runs(dep))
            if not run:
                continue
            for pk in rng.sample(sorted(run), min(3, len(run))):
                run[pk] = rng.choice(VS)
            r = rng.random()
            if r < 0.25 and day > 3:
                dd = day - rng.choice([1, 3, 7, 13, 14, 14, 15, 16])
                dd = max(dd, 0)
            else:
                dd = day
            self.scan(dep, dd, run)

    def plan(self, day, n):
        rng = self.rng
        slots = rng.choice([10, 30, 60, 150])
        st, j = self.post('ops', '/plans', dict(day=day, slots=slots))
        self.check('plan', st, j, 201)
        ups = j['plan']['upgrades']
        self.accept_req(day, 'plan', None)
        wins = {d: v['windows'] for d, v in self.m.deps.items()}
        # windows may have changed: no 'change' requests in this run
        seen = set()
        if len(ups) > slots:
            self.fail('plan too many', slots, len(ups))
        for u in ups:
            dep, pk, ver = u['deployment_id'], u['package'], u['version']
            if (dep, pk) in seen:
                self.fail('plan dup', None, u)
            seen.add((dep, pk))
            if day % 7 not in wins[dep]:
                self.fail('plan outside window', wins[dep], u)
            cur = self.runs(dep).get(pk)
            if cur is None or (pk, ver) not in self.m.released or not cmpv('plain', cur, ver) < 0:
                self.fail('plan bad upgrade', self.runs(dep).get(pk), u)
        if len(ups) < slots and n % 6 == 0:
            for dep in self.m.deps:
                if day % 7 not in wins[dep]:
                    continue
                for aid, pk, ver in self.holds_dep(dep):
                    if (dep, pk) in seen or self.accepted_on(dep, aid, day):
                        continue
                    rg = self.advs[aid]['ranges']
                    for v2 in VS:
                        if cmpv('plain', ver, v2) < 0 and not any(in_range('plain', v2, r) for r in rg):
                            self.fail('plan rule 4: %d of %d slots used but %s/%s closable by %s' % (len(ups), slots, dep, aid, v2), None, ups[:3])
        bydep = {}
        for u in ups:
            bydep.setdefault(u['deployment_id'], []).append(u)
        for dep, us in sorted(bydep.items()):
            new = dict(self.runs(dep))
            for u in us:
                if rng.random() < 0.75:
                    new[u['package']] = u['version']
            self.scan(dep, day, new)
        return len(ups), slots

    # ----- comparisons -----
    def fetch_all(self, q, caller='ops'):
        rows = []
        after = None
        pages = 0
        while True:
            qq = q + ('&' if q else '?') + 'limit=500' + ('&after=%s' % after if after else '')
            st, j = self.get('/exposures' + qq, caller)
            if st != 200:
                self.fail('GET exposures ' + qq, 200, [st, j])
            rows += j['exposures']
            pages += 1
            if not j['has_more']:
                return rows
            after = '%s/%s' % (rows[-1]['deployment_id'], rows[-1]['advisory_id'])

    def compare(self, as_of, known):
        q = '' if as_of is None else '?as_of=%d' % as_of + ('' if known is None else '&known=%d' % known)
        t = time.time()
        exp, summ = self.m.view(self.m.hi if as_of is None else as_of, known)[:2]
        tm = time.time() - t
        exp = [{k: v for k, v in e.items() if not k.startswith('_')} for e in exp]
        t = time.time()
        got = self.fetch_all(q)
        tg = time.time() - t
        for e in got:
            e.pop('via', None)
        if as_of is None:
            summ = dict(summ, day=self.m.hi)
        if got != exp:
            ks = {(e['deployment_id'], e['advisory_id']): e for e in exp}
            kg = {(e['deployment_id'], e['advisory_id']): e for e in got}
            n = 0
            for kk in sorted(set(ks) | set(kg)):
                if ks.get(kk) != kg.get(kk):
                    print('DIFF', kk, '\n  expected', ks.get(kk), '\n  got     ', kg.get(kk))
                    n += 1
                    if n > 5:
                        break
            self.fail('full exposure list as_of=%s known=%s' % (as_of, known), len(exp), len(got))
        st, j = self.get('/summary' + q)
        if (st, j) != (200, summ):
            self.fail('summary ' + q, summ, [st, j])
        print('  compared as_of=%s known=%s: %d exposures, summary %s (model %.1fs, service pages %.1fs)' % (as_of, known, len(exp), json.dumps(summ), tm, tg))

    def checkpoint(self, day):
        rng = self.rng
        hi = self.m.hi
        print('checkpoint day', day, 'hi', hi, 'accepted', len(self.m.log))
        self.compare(None, None)
        a = rng.randint(hi // 2, hi)
        self.compare(a, None)
        k = rng.randint(a, hi)
        self.compare(a, k)
        a = rng.randint(0, hi // 2)
        self.compare(a, rng.randint(a, hi))
        # a few deployments with as_of
        for dep in rng.sample(list(self.m.deps), 5):
            a2 = rng.randint(0, hi)
            v = self.m.view(a2)
            exp = dict(deployment=dict(deployment_id=dep, team_id=self.m.deps[dep]['team'], criticality=v[5][dep], windows=v[4][dep],
                                       packages=[dict(ecosystem='plain', package=p, version=ver) for p, ver in sorted(v[2][dep].items())],
                                       last_scan_day=v[3][dep][0] if v[3][dep] else None))
            st, j = self.get('/deployments/%s?as_of=%d' % (dep, a2))
            if (st, j) != (200, exp):
                self.fail('deployment as_of', exp, [st, j])
        # a team's list
        tm = self.m.deps['d001']['team']
        exp = [{k: v for k, v in e.items() if not k.startswith('_')} for e in self.m.view(self.m.hi)[0] if self.m.deps[e['deployment_id']]['team'] == tm]
        got = self.fetch_all('', tm)
        for e in got:
            e.pop('via', None)
        if got != exp:
            self.fail('team list', len(exp), len(got))

    def run(self):
        self.setup()
        t0 = time.time()
        self.load()
        for dep in self.m.deps:
            pk = {p: self.rng.choice(VS[:15]) for p in self.rng.sample(PK, 30)}
            self.scan(dep, 1, pk)
        print('loaded', int(time.time() - t0), 's')
        n = 0
        for day in range(2, 180):
            if day < 125:
                for _ in range(5):
                    if len(self.advs) < 600:
                        self.publish(day)
            if day > 5:
                for _ in range(self.rng.choice([0, 1, 1, 2])):
                    self.amend(day)
                if self.rng.random() < 0.2:
                    self.withdraw(day)
                if self.rng.random() < 0.5:
                    self.flag(day)
            self.late_scans(day)
            if day > 5:
                self.accept_some(day)
            u, s = self.plan(day, n)
            n += 1
            if day % 30 == 0:
                print('day', day, 'advisories', len(self.advs), 'plan upgrades', u, '/', s, 'requests', self.nreq, '%ds' % (time.time() - t0))
            if day in (60, 120, 179):
                if self.a.restart_cmd and day != 179:
                    self.restart()
                self.checkpoint(day)
        if self.a.restart_cmd:
            self.restart()
            self.compare(None, None)
        print('slowest by endpoint:')
        for k, (dt, p) in sorted(self.lat.items(), key=lambda t: -t[1][0])[:8]:
            print('   %.3fs %s %s' % (dt, k, p))
        print('OK full size: requests=%d accepted=%d hi=%d advisories=%d total %ds' % (self.nreq, len(self.m.log), self.m.hi, len(self.advs), time.time() - t0))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--restart-cmd', default=None)
    a = ap.parse_args()
    a.steps = 0
    Full(a).run()
