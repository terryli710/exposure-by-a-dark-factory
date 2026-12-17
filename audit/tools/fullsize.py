"""Full-size comparison: 20 teams, 300 deployments, 100 packages, 3000 releases, 600 advisories,
30 packages per deployment, 180 days.  Every response is compared with the oracle model.
usage: fullsize.py URL SEED [restart-cmd]"""
import sys, os, time, random, subprocess, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle as O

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
        self.pkgs = ['pk%02d' % i for i in range(100)]
        self.keyn = 0
        self.allv = {}
    def post(self, who, path, body, ep, pathid=None):
        return self.do_post((who,), path, body, ep, pathid=pathid)
    def ver(self, rng):
        return '%d.%d.%d' % (rng.randint(0, 4), rng.randint(0, 12), rng.randint(0, 9))
    def run(self):
        self.setup(); m, rng = self.m, self.rng
        t0 = time.time()
        # initial releases: 2000 (20 per package)
        for p in self.pkgs:
            vs = set()
            while len(vs) < 20: vs.add(self.ver(rng))
            self.allv[p] = sorted(vs, key=O.vtuple)
            for v in vs: self.post('feed', '/releases', {'package': p, 'version': v, 'day': 0}, 'release')
        print('releases done %.0fs' % (time.time() - t0), flush=True)
        # advisories: 300 at day 0
        def newadv(i, day):
            p = rng.choice(self.pkgs); vs = self.allv[p]
            rg = []
            for _ in range(rng.choice([1, 1, 2, 3, 10])):
                a, b = sorted(rng.sample(vs, 2), key=O.vtuple)
                rg.append(rng.choice([{'introduced': a, 'fixed': b}, {'introduced': None, 'fixed': b}, {'introduced': a, 'fixed': None}]))
            self.post('feed', '/advisories', {'advisory_id': 'ADV-%04d' % i, 'package': p, 'ranges': rg,
                      'severity': rng.choice([rng.randint(0, 100), 39, 40, 69, 70, 89, 90, 100]), 'likelihood': rng.randint(0, 1000), 'day': day}, 'advisory')
        for i in range(300): newadv(i, 0)
        # initial scans: 30 packages each
        for d in m.deps:
            pk = rng.sample(self.pkgs, 30)
            self.post('scanner', '/deployments/%s/scans' % d, {'day': 0, 'packages': [{'package': p, 'version': rng.choice(self.allv[p])} for p in pk]}, 'scan', pathid=d)
        print('initial scans done %.0fs exposures=%d' % (time.time() - t0, len(m.exp)), flush=True)
        self.check_reads(full=False)
        nadv, nrel = 300, 2000
        for day in range(1, 181):
            for _ in range(rng.randint(0, 4)):
                if nadv < 600: newadv(nadv, day); nadv += 1
            for _ in range(min(6, 3000 - nrel)):
                p = rng.choice(self.pkgs); v = self.ver(rng)
                if self.post('feed', '/releases', {'package': p, 'version': v, 'day': day}, 'release') and v in m.rel.get(p, ()) and v not in self.allv[p]:
                    self.allv[p] = sorted(self.allv[p] + [v], key=O.vtuple); nrel += 1
            for _ in range(2):
                if m.adv:
                    a = rng.choice(list(m.adv))
                    self.post('feed', '/advisories/%s/exploited' % a, {'day': day}, 'exploited', pathid=a)
            for _ in range(3):
                d = rng.choice(list(m.deps)); body = {'day': day}
                if rng.random() < .5: body['criticality'] = rng.randint(1, 5)
                if rng.random() < .5 or len(body) == 1: body['windows'] = rng.sample(range(7), rng.randint(1, 4))
                self.post('ops', '/deployments/%s/changes' % d, body, 'change', pathid=d)
            for _ in range(8):  # self deploys
                d = rng.choice(list(m.deps)); cur = dict(m.deps[d]['run'])
                for p in rng.sample(list(cur), min(len(cur), 3)): cur[p] = rng.choice(self.allv[p])
                self.post('scanner', '/deployments/%s/scans' % d, {'day': day, 'packages': [{'package': p, 'version': v} for p, v in cur.items()]}, 'scan', pathid=d)
            self.last_plan = None
            self.post('ops', '/plans', {'day': day, 'slots': rng.choice([5, 20, 100, 400, 1000, 1000])}, 'plan')
            pl = self.last_plan
            if pl:
                byd = {}
                for u in pl['upgrades']: byd.setdefault(u['deployment_id'], {})[u['package']] = u['version']
                for d, ups in byd.items():
                    if rng.random() < .9:
                        cur = dict(m.deps[d]['run']); cur.update(ups)
                        self.post('scanner', '/deployments/%s/scans' % d, {'day': day, 'packages': [{'package': p, 'version': v} for p, v in cur.items()]}, 'scan', pathid=d)
            got = self.get('/summary', ('ops',))
            if got != (200, m.summary()): self.fail('summary day %d' % day, m.summary(), got)
            if day % 15 == 0:
                self.check_exposures(None, None); self.check_reads(full=False)
                print('day %d exposures=%d plans=%d upgrades_last=%d req=%d %.0fs' % (day, len(m.exp), len(m.plans), len(pl['upgrades']) if pl else -1, self.nreq, time.time() - t0), flush=True)
            if self.a.restart_cmd and day in (60, 120):
                self.restart(); self.check_reads(full=True)
        self.check_reads(full=True)
        print('FULLSIZE OK releases=%d advisories=%d exposures=%d requests=%d' % (sum(len(v) for v in m.rel.values()), len(m.adv), len(m.exp), self.nreq))
        print('max latency per kind:', {k: round(v, 3) for k, v in sorted(self.lat.items(), key=lambda x: -x[1])[:12]})
        t = time.time(); r = self.http.get('/_test/export'); print('export %.2fs %d bytes' % (time.time() - t, len(r.content)))
        ex = r.content
        t = time.time(); r2 = self.http.post('/_test/reset', json=self.reset_body); self.http.post('/_test/import', content=ex, headers={'Content-Type': 'application/json'}, timeout=30); print('reset+import %.2fs' % (time.time() - t))
        self.check_reads(full=True); print('after import reads OK')

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--url', required=True); ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--restart-cmd', default=None)
    a = ap.parse_args(); a.steps = 0; a.teams = 20; a.deps = 300; a.pkgs = 100; a.check_every = 0; a.restart_every = 0; a.tokens_form = 'a'
    Full(a).run()
