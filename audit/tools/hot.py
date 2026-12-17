"""Hot shape: one package carries most releases and all advisories (10 ranges each); every deployment runs it."""
import sys, os, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle as O, fullsize as F

class Hot(F.Full):
    def run(self):
        self.setup(); m, rng = self.m, self.rng
        t0 = time.time()
        NV, NA = self.a.nv, self.a.na
        vs = set()
        while len(vs) < NV: vs.add('%d.%d.%d' % (rng.randint(0, 9), rng.randint(0, 20), rng.randint(0, 20)))
        vs = sorted(vs, key=O.vtuple); self.allv = {'hot': vs}
        for v in vs: self.post('feed', '/releases', {'package': 'hot', 'version': v, 'day': 0}, 'release')
        others = ['pk%02d' % i for i in range(29)]
        for p in others:
            self.allv[p] = ['1.0.0', '1.1.0', '2.0.0']
            for v in self.allv[p]: self.post('feed', '/releases', {'package': p, 'version': v, 'day': 0}, 'release')
        for i in range(NA):
            rg = []
            for _ in range(10):
                a, b = sorted(rng.sample(vs, 2), key=O.vtuple); rg.append({'introduced': a, 'fixed': b} if rng.random() < .8 else {'introduced': None, 'fixed': b})
            self.post('feed', '/advisories', {'advisory_id': 'H%04d' % i, 'package': 'hot', 'ranges': rg, 'severity': rng.randint(0, 100), 'likelihood': 5, 'day': 0}, 'advisory')
        for d in m.deps:
            pk = [('hot', rng.choice(vs))] + [(p, rng.choice(self.allv[p])) for p in others]
            self.post('scanner', '/deployments/%s/scans' % d, {'day': 0, 'packages': [{'package': p, 'version': v} for p, v in pk]}, 'scan', pathid=d)
        print('loaded %.0fs exposures=%d' % (time.time() - t0, len(m.exp)), flush=True)
        self.check_exposures(None, None); self.check_reads()
        for day in range(1, self.a.days + 1):
            self.last_plan = None
            self.post('ops', '/plans', {'day': day, 'slots': rng.choice([1000, 50, 1000])}, 'plan')
            pl = self.last_plan; byd = {}
            for u in pl['upgrades']: byd.setdefault(u['deployment_id'], {})[u['package']] = u['version']
            for d, ups in byd.items():
                cur = dict(m.deps[d]['run']); cur.update(ups)
                self.post('scanner', '/deployments/%s/scans' % d, {'day': day, 'packages': [{'package': p, 'version': v} for p, v in cur.items()]}, 'scan', pathid=d)
            got = self.get('/summary', ('ops',))
            if got != (200, m.summary()): self.fail('summary', m.summary(), got)
            print('day %d upgrades=%d exposures=%d %.0fs' % (day, len(pl['upgrades']), len(m.exp), time.time() - t0), flush=True)
        self.check_exposures(None, None); self.check_reads(full=True)
        print('HOT OK; max latency:', {k: round(v, 3) for k, v in sorted(self.lat.items(), key=lambda x: -x[1])[:6]})
        t = time.time(); r = self.http.get('/_test/export'); print('export %.2fs %d bytes' % (time.time() - t, len(r.content)))
        t = time.time(); self.http.post('/_test/reset', json=self.reset_body); r = self.http.post('/_test/import', content=r.content, headers={'Content-Type': 'application/json'}, timeout=30); print('import %d %.2fs' % (r.status_code, time.time() - t))
        self.check_reads(full=True); print('after import OK')

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--url', required=True); ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--nv', type=int, default=80); ap.add_argument('--na', type=int, default=100); ap.add_argument('--days', type=int, default=4)
    a = ap.parse_args(); a.steps = 0; a.teams = 20; a.deps = 300; a.pkgs = 100; a.check_every = 0; a.restart_every = 0; a.tokens_form = 'a'; a.restart_cmd = None
    Hot(a).run()
