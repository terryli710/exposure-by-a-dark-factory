"""Stage-3 full-size comparison: 20 teams, 300 deployments, 100 packages (25 names x 4 ecosystems),
3000 releases, 600 advisories, 30 packages per deployment, 180 days, with yanks and freezes.
Every response is compared with the oracle model.  usage: fullsize3.py --url URL --seed N [--restart-cmd CMD]"""
import sys, os, time, random, argparse, functools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle3 as O
import vers

O.Model.rule4_mode = os.environ.get('RULE4', 'single')

class Full(O.Runner):
    def __init__(self, a):
        super().__init__(a)
        self.lat = {}
    def call(self, method, path, token=None, body=None, key=None, raw=None):
        t = time.time(); r = super().call(method, path, token, body, key, raw); dt = time.time() - t
        k = method + ' ' + ('/'.join(path.split('/')[:2]) if not path.startswith('/_') else path)
        if dt > self.lat.get(k, 0): self.lat[k] = dt
        return r
    def get(self, path, caller=None, token=None, params=None):
        t = time.time(); r = super().get(path, caller, token, params); dt = time.time() - t
        k = 'GET ' + '/'.join(path.split('/')[:2])
        if dt > self.lat.get(k, 0): self.lat[k] = dt
        return r
    def setup(self):
        rng = self.rng
        teams = [{'team_id': 'team%02d' % i, 'token': 'tk%02d' % i} for i in range(20)]
        deps = [{'deployment_id': 'dep%03d' % i, 'team_id': teams[i % 20]['team_id'], 'criticality': rng.randint(1, 5),
                 'windows': rng.sample(range(7), rng.randint(1, 4))} for i in range(300)]
        self.reset_body = {'teams': teams, 'deployments': deps, 'feed_token': 'tfeed', 'scanner_token': 'tscan', 'ops_token': 'tops'}
        assert self.call('POST', '/_test/reset', body=self.reset_body)[0] == 204
        self.m = O.Model(self.reset_body)
        self.pkgs = [(e, 'pk%02d' % i) for e in O.ECOS for i in range(25)]
        self.keyn = 0
        self.allv = {pk: [] for pk in self.pkgs}
    def post(self, who, path, body, ep, pathid=None):
        return self.do_post(who if isinstance(who, tuple) else (who,), path, body, ep, pathid=pathid)
    def ver(self, e, rng):
        # small domains so that many spellings of the same version occur
        for _ in range(50):
            s = vers.rnd(e, rng)
            if len(s) <= 40 and vers.parse(e, s) is not None:
                return s
        return {'plain': '1.0.0', 'wren': '1.0.0', 'heron': '1', 'crane': '1'}[e]
    def cmpkey(self, e):
        return functools.cmp_to_key(lambda x, y: O.cmpv(e, x, y))
    def mkreq(self, pk, maxn=10):
        rng = self.rng
        n = rng.choice([0, 1, 2, 3, 5, 10, 10])
        names = rng.sample([p for p in self.pkgs if p[0] == pk[0] and p != pk and len(self.allv[p]) >= 2], min(n, 24))
        out = []
        for q in names[:maxn]:
            vs = self.allv[q]
            a, b = sorted(rng.sample(range(len(vs)), 2))
            A, B = rng.choice(self.cls_spell(q, vs[a])), rng.choice(self.cls_spell(q, vs[b]))
            out.append({'package': q[1], 'range': rng.choice([{'introduced': A, 'fixed': B}, {'introduced': None, 'fixed': B}, {'introduced': A, 'fixed': None}])})
        return out
    def release(self, pk, v, day, req=False):
        body = self.with_eco(pk, {'package': pk[1], 'version': v, 'day': day})
        if req:
            body['requires'] = self.mkreq(pk)
        got = self.post('feed', '/releases', body, 'release')
        if got[0] == 201:
            self.allv[pk] = sorted(self.allv[pk] + [v], key=self.cmpkey(pk[0]))
    def run(self):
        self.setup(); m, rng = self.m, self.rng
        t0 = time.time()
        nrel = 0
        for pk in self.pkgs:
            tries = 0
            while len(self.allv[pk]) < 8 and tries < 200:
                tries += 1; self.release(pk, self.ver(pk[0], rng), 0)
            nrel += len(self.allv[pk])
        for pk in self.pkgs:
            tries = 0; n0 = len(self.allv[pk])
            while len(self.allv[pk]) < 20 and tries < 200:
                tries += 1; self.release(pk, self.ver(pk[0], rng), 0, req=True)
            nrel += len(self.allv[pk]) - n0
        print('releases done %.0fs: %d' % (time.time() - t0, nrel), flush=True)
        def newadv(i, day):
            pk = rng.choice([p for p in self.pkgs if len(self.allv[p]) >= 2]); vs = self.allv[pk]
            rg = []
            for _ in range(rng.choice([1, 1, 2, 3, 10])):
                a, b = sorted(rng.sample(range(len(vs)), 2))
                A, B = rng.choice(self.cls_spell(pk, vs[a])), rng.choice(self.cls_spell(pk, vs[b]))
                rg.append(rng.choice([{'introduced': A, 'fixed': B}, {'introduced': None, 'fixed': B}, {'introduced': A, 'fixed': None}]))
            self.post('feed', '/advisories', self.with_eco(pk, {'advisory_id': 'ADV-%04d' % i, 'package': pk[1], 'ranges': rg,
                      'severity': rng.choice([rng.randint(0, 100), 39, 40, 69, 70, 89, 90, 100]), 'likelihood': rng.randint(0, 1000), 'day': day}), 'advisory')
        for i in range(300): newadv(i, 0)
        for d in m.deps:
            pks = rng.sample([p for p in self.pkgs if self.allv[p]], 30)
            self.post('scanner', '/deployments/%s/scans' % d, {'day': 0, 'packages': [self.with_eco(p, {'package': p[1], 'version': rng.choice(self.allv[p])}) for p in pks]}, 'scan', pathid=d)
        print('initial scans done %.0fs exposures=%d' % (time.time() - t0, len(m.exp)), flush=True)
        self.check_reads(full=False)
        nadv = 300
        for day in range(1, 181):
            for _ in range(rng.randint(0, 4)):
                if nadv < 600: newadv(nadv, day); nadv += 1
            for _ in range(min(6, 3000 - nrel)):
                pk = rng.choice(self.pkgs); before = len(self.allv[pk]); self.release(pk, self.ver(pk[0], rng), day, req=rng.random() < .8); nrel += len(self.allv[pk]) - before
            for _ in range(2):
                a = rng.choice(list(m.adv))
                self.post('feed', '/advisories/%s/exploited' % a, {'day': day}, 'exploited', pathid=a)
            for _ in range(2):  # yanks
                pk = rng.choice(self.pkgs)
                if len(self.allv[pk]) > 3:
                    v = rng.choice(self.allv[pk])
                    self.post('feed', '/yanks', self.with_eco(pk, {'package': pk[1], 'version': v, 'day': day}), 'yank')
            for _ in range(3):  # freezes
                d = rng.choice(list(m.deps)); fr = day + rng.randint(0, 6)
                self.post(('ops',), '/freezes', {'deployment_id': d, 'from': fr, 'until': fr + rng.randint(0, 10), 'day': day}, 'freeze')
            for _ in range(3):
                d = rng.choice(list(m.deps)); body = {'day': day}
                if rng.random() < .5: body['criticality'] = rng.randint(1, 5)
                if rng.random() < .5 or len(body) == 1: body['windows'] = rng.sample(range(7), rng.randint(1, 4))
                self.post('ops', '/deployments/%s/changes' % d, body, 'change', pathid=d)
            for _ in range(8):
                d = rng.choice(list(m.deps)); cur = dict(m.deps[d]['run'])
                for pk in rng.sample(list(cur), min(len(cur), 3)): cur[pk] = rng.choice(self.cls_spell(pk, rng.choice(self.allv[pk])))
                self.post('scanner', '/deployments/%s/scans' % d, {'day': day, 'packages': [self.with_eco(p, {'package': p[1], 'version': v}) for p, v in cur.items()]}, 'scan', pathid=d)
            self.last_plan = None
            self.post('ops', '/plans', {'day': day, 'slots': rng.choice([5, 20, 100, 400, 1000, 1000])}, 'plan')
            pl = self.last_plan
            if pl:
                byd = {}
                for u in pl['upgrades']: byd.setdefault(u['deployment_id'], {})[(u['ecosystem'], u['package'])] = u['version']
                for d, ups in byd.items():
                    if rng.random() < .9:
                        cur = dict(m.deps[d]['run']); cur.update(ups)
                        self.post('scanner', '/deployments/%s/scans' % d, {'day': day, 'packages': [self.with_eco(p, {'package': p[1], 'version': v}) for p, v in cur.items()]}, 'scan', pathid=d)
            got = self.get('/summary', ('ops',))
            if got != (200, m.summary()): self.fail('summary day %d' % day, m.summary(), got)
            if day % 15 == 0:
                self.check_exposures(None, None, None); self.check_reads(full=False)
                if day % 45 == 0: self.check_asof()
                print('day %d exposures=%d plans=%d upgrades_last=%d req=%d %.0fs' % (day, len(m.exp), len(m.plans), len(pl['upgrades']) if pl else -1, self.nreq, time.time() - t0), flush=True)
            if self.a.restart_cmd and day in (60, 120):
                self.restart(); self.check_reads(full=True)
        self.check_reads(full=True)
        pk_run = sum(len(x['run']) for x in m.deps.values())
        print('FULLSIZE OK releases=%d advisories=%d exposures=%d requests=%d deployed_packages=%d yanked=%d' % (sum(len(v) for v in m.rel.values()), len(m.adv), len(m.exp), self.nreq, pk_run, len(m.yanked)))
        print('max latency per kind:', {k: round(v, 3) for k, v in sorted(self.lat.items(), key=lambda x: -x[1])[:12]})
        t = time.time(); r = self.http.get('/_test/export'); print('export %.2fs %d bytes' % (time.time() - t, len(r.content)))
        ex = r.content
        t = time.time(); self.http.post('/_test/reset', json=self.reset_body); r2 = self.http.post('/_test/import', content=ex, headers={'Content-Type': 'application/json'}, timeout=30)
        print('reset+import %.2fs status %d' % (time.time() - t, r2.status_code))
        self.check_reads(full=True); print('after import reads OK')
        for a in (0, 1, 90, 179, 180): self.check_exposures(None, None, None, a)
        print('as_of sweep after import OK')
    def cls_spell(self, pk, v):
        return [v] + O.spell_variants(pk[0], v, self.rng)[:1]

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--url', required=True); ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--restart-cmd', default=None)
    a = ap.parse_args(); a.steps = 0; a.teams = 20; a.deps = 300; a.pkgs = 100; a.check_every = 0; a.restart_every = 0
    Full(a).run()
