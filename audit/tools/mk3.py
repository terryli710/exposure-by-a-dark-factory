import re,sys
src=open('oracle2.py').read()
def rep(old,new,cnt=1):
    global src
    assert src.count(old)>=1,(old[:60])
    src=src.replace(old,new,cnt)

rep('"""Auditor oracle for Exposure stage 2 (ecosystems, shared slots, yanks, freezes).',
    '"""Auditor oracle for Exposure stage 3 (requires, via, as_of history, rule 3 sentence, rule 4 sets).\nBuilt on oracle2 (stage 2).  as_of answers are worked out from scratch by replaying the accepted\nrequests with day <= as_of.')
rep("        self.day = 0\n        self.idem = {}\n        self.accepted = []\n",
    "        self.day = 0\n        self.idem = {}\n        self.accepted = []\n        self.relreq = {}\n        self.hist = []\n        self.reset_body = body\n        self._rc = {}\n")

# exposure_view with via
rep('''"version": self.deps[d]['run'][pk], "opened_day": e['opened_day'],''',
    '''"version": self.deps[d]['run'][pk], "via": self.via(d, pk), "opened_day": e['opened_day'],''')

# new methods
rep("    def exposures_sorted(self, team=None, dep=None, eco=None):", '''    def reqs_of(self, pk, ver):
        return self.relreq.get((pk[0], pk[1], self.canon(pk[0], ver)), [])

    def via(self, d, pk):
        run = self.deps[d]['run']
        e = pk[0]
        pkgs = [q for q in run if q[0] == e]
        edges = {q: [(e, r['package']) for r in self.reqs_of(q, run[q]) if (e, r['package']) in run] for q in pkgs}
        required = {t for q in pkgs for t in edges[q]}
        out = set()
        for t in pkgs:
            if t in required:
                continue
            seen = {t}
            st = [t]
            while st:
                x = st.pop()
                for y in edges[x]:
                    if y not in seen:
                        seen.add(y)
                        st.append(y)
            if pk in seen:
                out.add(t[1])
        return sorted(out)

    def rule3_ok(self, nr, up):
        """requirements of and on upgraded packages hold after the upgrades (nr: package -> version after)"""
        for U in up:
            for r in self.reqs_of(U, nr[U]):
                q = (U[0], r['package'])
                if q not in nr or not in_range(U[0], nr[q], r['range']):
                    return False
        for X, vx in nr.items():
            for U in up:
                if X[0] != U[0] or X == U:
                    continue
                for r in self.reqs_of(X, vx):
                    if r['package'] == U[1] and not in_range(U[0], nr[U], r['range']):
                        return False
        return True

    def closed_by(self, d, nr):
        out = set()
        for (dd, a) in self.exp:
            if dd != d:
                continue
            adv = self.adv[a]
            pk = (adv['ecosystem'], adv['package'])
            if pk in nr and not in_any(adv['ecosystem'], nr[pk], adv['ranges']):
                out.add(a)
        return out

    def replay(self, asof):
        key = (asof, len(self.hist))
        if key in self._rc:
            return self._rc[key]
        rm = Model(self.reset_body)
        for ep, b, pathid in self.hist:
            if b['day'] <= asof:
                rm.apply_state(ep, b, pathid)
        rm.day = asof
        if len(self._rc) > 40:
            self._rc.clear()
        self._rc[key] = rm
        return rm

    def apply_state(self, ep, b, pathid):
        day = b['day']
        if ep == 'release':
            e = eco_of(b)
            pk = (e, b['package'])
            self.rel.setdefault(pk, {})[self.canon(e, b['version'])] = b['version']
            self.relreq[(e, b['package'], self.canon(e, b['version']))] = b.get('requires', [])
        elif ep == 'advisory':
            a = b['advisory_id']
            self.adv[a] = dict(ecosystem=eco_of(b), package=b['package'], ranges=b['ranges'], severity=b['severity'],
                               likelihood=b['likelihood'], published_day=day, exploited_day=None)
            for d in self.deps:
                if self.holds(d, a):
                    self.exp[(d, a)] = dict(opened_day=day, fix_by=day + sla(b['severity']))
        elif ep == 'exploited':
            self.adv[pathid]['exploited_day'] = day
        elif ep == 'scan':
            x = self.deps[pathid]
            x['run'] = {(eco_of(p), p['package']): p['version'] for p in b['packages']}
            x['last_scan'] = day
            self.refresh_dep(pathid, day)
        elif ep == 'change':
            x = self.deps[pathid]
            if 'criticality' in b:
                x['criticality'] = b['criticality']
            if 'windows' in b:
                x['windows'] = list(b['windows'])

    def exposures_sorted(self, team=None, dep=None, eco=None):''')

# check_plan: collect per deployment ups, rule3 requirement sentence, rule 4 sets
rep("        classes = set()\n        plain_n = 0\n        for u in ups:",
    "        classes = set()\n        plain_n = 0\n        byd = {}\n        for u in ups:")
rep("            if e == 'plain':\n                plain_n += 1\n            else:\n                classes.add((e, p, self.canon(e, v)))\n        used = plain_n + len(classes)",
    "            byd.setdefault(d, {})[pk] = v\n            if e == 'plain':\n                plain_n += 1\n            else:\n                classes.add((e, p, self.canon(e, v)))\n        used = plain_n + len(classes)\n        if not errs:\n            for d, pu in byd.items():\n                nr = dict(self.deps[d]['run'])\n                nr.update(pu)\n                if not self.rule3_ok(nr, set(pu)):\n                    errs.append('%s: requirement of or on an upgraded package does not hold after the plan' % d)")
# replace old rule-4 block
i=src.index("        if used < slots and not os.environ.get('ORACLE_FAST'):")
j=src.index("        return errs\n", i)
new='''        if used < slots and not errs and not os.environ.get('ORACLE_FAST'):
            for d, x in self.deps.items():
                if day % 7 not in x['windows'] or self.frozen(d, day):
                    continue
                pu = byd.get(d, {})
                nr0 = dict(x['run'])
                nr0.update(pu)
                base = self.closed_by(d, nr0)
                if not any(dd == d for (dd, a) in self.exp):
                    continue
                cands = []
                for pk, run in x['run'].items():
                    if pk in pu:
                        continue
                    e = pk[0]
                    vs = [v for c, v in self.rel.get(pk, {}).items()
                          if (e, pk[1], c) not in self.yanked and cmpv(e, v, run) > 0]
                    if vs:
                        cands.append((pk, vs))
                found = self.find_set(d, cands, 0, {}, nr0, pu, classes, plain_n, slots, base)
                if found:
                    errs.append('plan uses %d<%d slots but set %s on %s would close an exposure' % (used, slots, found, d))
                    break
'''
src=src[:i]+new+src[j:]
rep("# ---------- request validation (body only) ----------", '''def _find_set(self, d, cands, i, chosen, nr0, pu, classes, plain_n, slots, base):
    if i == len(cands):
        if not chosen:
            return None
        nr = dict(nr0)
        nr.update(chosen)
        up = set(pu) | set(chosen)
        cost = plain_n + len(classes)
        cl = set(classes)
        for (e, p), v in chosen.items():
            if e == 'plain':
                cost += 1
            else:
                c = (e, p, self.canon(e, v))
                if c not in cl:
                    cl.add(c)
                    cost += 1
        if cost > slots:
            return None
        if not self.rule3_ok(nr, up):
            return None
        if self.closed_by(d, nr) - base:
            return dict(chosen)
        return None
    r = self.find_set(d, cands, i + 1, chosen, nr0, pu, classes, plain_n, slots, base)
    if r:
        return r
    pk, vs = cands[i]
    for v in vs:
        chosen[pk] = v
        # cost prune
        cost = plain_n + len(classes) + sum(1 for q in chosen if q[0] == 'plain') + len({(q[0], q[1], self.canon(q[0], v2)) for q, v2 in chosen.items() if q[0] != 'plain'} - classes)
        if cost <= slots:
            r = self.find_set(d, cands, i + 1, chosen, nr0, pu, classes, plain_n, slots, base)
        else:
            r = None
        del chosen[pk]
        if r:
            return r
    return None


Model.find_set = _find_set


# ---------- request validation (body only) ----------''')

# v_release with requires
rep('''def v_release(b):
    if not keys_exact_opt(b, ['package', 'version', 'day'], ['ecosystem']):
        return False
    e = eco_of(b)
    return e is not None and valid_pkg(b['package']) and v_version(e, b['version']) and valid_day(b['day'])''',
'''def v_requires(e, own, rq):
    if not isinstance(rq, list) or len(rq) > 10:
        return False
    names = set()
    for x in rq:
        if not keys_exact(x, ['package', 'range']):
            return False
        if not valid_pkg(x['package']) or x['package'] == own or x['package'] in names:
            return False
        names.add(x['package'])
        if not v_range(e, x['range']):
            return False
    return True


def v_release(b):
    if not keys_exact_opt(b, ['package', 'version', 'day'], ['ecosystem', 'requires']):
        return False
    e = eco_of(b)
    return (e is not None and valid_pkg(b['package']) and v_version(e, b['version']) and valid_day(b['day'])
            and ('requires' not in b or v_requires(e, b['package'], b['requires'])))''')

# apply release
rep("            m.rel.setdefault(pk, {})[m.canon(e, b['version'])] = b['version']\n            self.done(ck, path, canon, got, 201, {'release': {'ecosystem': e, 'package': b['package'], 'version': b['version'], 'day': day}}, day)",
    "            m.rel.setdefault(pk, {})[m.canon(e, b['version'])] = b['version']\n            m.relreq[(e, b['package'], m.canon(e, b['version']))] = b.get('requires', [])\n            self.done(ck, path, canon, got, 201, {'release': {'ecosystem': e, 'package': b['package'], 'version': b['version'], 'day': day, 'requires': b.get('requires', [])}}, day)")
rep("        m.accepted.append((ep, path, b))\n",
    "        m.accepted.append((ep, path, b))\n        if ep in ('release', 'advisory', 'exploited', 'scan', 'change'):\n            m.hist.append((ep, b, pathid))\n")

# check_exposures with asof
rep("    def check_exposures(self, team, dep, eco):\n        m = self.m\n        exp_all = m.exposures_sorted(team, dep, eco)",
    "    def check_exposures(self, team, dep, eco, asof=None):\n        m = self.m if asof is None else self.m.replay(asof)\n        exp_all = m.exposures_sorted(team, dep, eco)")
rep("            if after:\n                params['after'] = after\n            st, j = self.get('/exposures', caller, params=params)",
    "            if after:\n                params['after'] = after\n            if asof is not None:\n                params['as_of'] = asof\n            st, j = self.get('/exposures', caller, params=params)")
rep("            params = {'ecosystem': eco} if eco else None\n            st, j = self.get('/exposures', ('ops',), params=params)",
    "            params = {'ecosystem': eco} if eco else {}\n            if asof is not None:\n                params['as_of'] = asof\n            st, j = self.get('/exposures', ('ops',), params=params or None)")

# check_reads: as_of
rep("        d = self.rng.choice(list(m.deps))\n        self.check_exposures(m.deps[d]['team_id'] if self.rng.random() < .5 else None, d, self.rng.choice([None] + list(ECOS)))\n",
    "        d = self.rng.choice(list(m.deps))\n        self.check_exposures(m.deps[d]['team_id'] if self.rng.random() < .5 else None, d, self.rng.choice([None] + list(ECOS)))\n        for _ in range(3 if full else 1):\n            self.check_asof()\n\n    def check_asof(self):\n        m, r = self.m, self.rng\n        a = r.choice([0, m.day, r.randint(0, m.day), r.randint(0, m.day), max(0, m.day - 1)])\n        rm = m.replay(a)\n        got = self.get('/summary', ('ops',), params={'as_of': a})\n        if got != (200, rm.summary()):\n            self.fail('summary as_of=%d' % a, rm.summary(), got)\n        for d in r.sample(list(m.deps), min(3, len(m.deps))):\n            for tc in (('ops',), ('team', m.deps[d]['team_id'])):\n                got = self.get('/deployments/' + d, tc, params={'as_of': a})\n                if got != (200, {'deployment': rm.dep_view(d)}):\n                    self.fail('deployment %s as_of=%d' % (d, a), rm.dep_view(d), got)\n        self.check_exposures(None, None, None, a)\n        self.check_exposures(None, None, r.choice(ECOS), a)\n        t = r.choice(list(m.teams))\n        self.check_exposures(t, None, None, a)\n        d = r.choice(list(m.deps))\n        self.check_exposures(None, d, None, a)\n")

# misc: bad as_of
rep("        c = r.randint(0, 6)\n        if c == 0:", "        c = r.randint(0, 7)\n        if c == 7:\n            bad = ['abc', '', '1.5', '-1', '+1', ' 1', '01', '1e2', '0x1', 'null', str(m.day + 1), str(m.day + 1000), '9' * 30]\n            for ex in ('/exposures', '/summary'):\n                v = r.choice(bad)\n                st, j = self.get(ex, ('ops',), params={'as_of': v})\n                if st != 422:\n                    self.fail('%s as_of=%r' % (ex, v), 422, (st, j))\n            d = r.choice(list(m.deps))\n            st, j = self.get('/deployments/' + d, ('ops',), params={'as_of': r.choice(bad)})\n            if st != 422:\n                self.fail('deployment bad as_of', 422, (st, j))\n            st, j = self.get('/deployments/nodepx', ('ops',), params={'as_of': 'abc'})\n            self.same_err(self.err(404, 'not_found'), (st, j), 'unknown dep with bad as_of')\n            st, j = self.get('/exposures', ('ops',), params={'limit': 0, 'as_of': 0})\n            if st != 422:\n                self.fail('limit=0 with as_of', 422, (st, j))\n            self.same_err(self.err(403, 'forbidden'), self.get('/summary', ('team', r.choice(list(m.teams))), params={'as_of': 'abc'}), 'team summary bad as_of')\n            r2 = self.http.get('/summary?as_of=0&as_of=0', headers={'Authorization': 'Bearer tops'})\n            if r2.status_code != 422:\n                self.fail('repeated as_of', 422, r2.status_code)\n        elif c == 0:")

# release generation
rep("            body = self.with_eco(pk, {'package': pk[1], 'version': self.pick_text(pk[0]), 'day': day})\n            self.do_post(('feed',), '/releases', self.mutate(body), 'release')",
    "            body = self.with_eco(pk, {'package': pk[1], 'version': self.pick_text(pk[0]), 'day': day})\n            if r.random() < .6:\n                body['requires'] = self.gen_requires(pk)\n            self.do_post(('feed',), '/releases', self.mutate(body), 'release')")
rep("    def ep_of(self, path):", '''    def gen_requires(self, pk):
        r = self.rng
        e = pk[0]
        names = [n for (ee, n) in self.pkgs if ee == e and n != pk[1]]
        k = r.choice([0, 1, 1, 1, 2, 2, 3, 10, 11])
        pool = names + ['zz-never'] + ['n%d' % i for i in range(12)] if k > 3 else names + ['zz-never']
        out, used = [], set()
        for _ in range(k):
            nm = r.choice(pool)
            if nm in used:
                continue
            used.add(nm)
            out.append({'package': nm, 'range': self.rand_range(e)})
        if k > 5:
            out = [{'package': 'n%d' % i, 'range': self.rand_range(e)} for i in range(k)]
        if out and r.random() < .03:
            out.append(dict(out[0]))
        if r.random() < .02:
            out.append({'package': pk[1], 'range': self.rand_range(e)})
        if out and r.random() < .02:
            out[0]['ecosystem'] = e
        return out

    def ep_of(self, path):''')
open('oracle3.py','w').write(src)

# ---- second pass: rule4 single mode for full size ----
src=open('oracle3.py').read()
rep("def _find_set(self, d, cands, i, chosen, nr0, pu, classes, plain_n, slots, base):\n    if i == len(cands):",
"""def _find_single(self, d, cands, nr0, pu, classes, plain_n, slots, base):
    \"\"\"sound but incomplete rule-4 check for full size: single extra upgrade (plus nothing else)\"\"\"
    for pk, vs in cands:
        for v in vs:
            nr = dict(nr0)
            nr[pk] = v
            if not (self.closed_by(d, nr) - base):
                continue
            cost = plain_n + len(classes)
            if pk[0] == 'plain' or (pk[0], pk[1], self.canon(pk[0], v)) not in classes:
                cost += 1
            if cost > slots:
                continue
            if self.rule3_ok(nr, set(pu) | {pk}):
                return {pk: v}
    return None


def _find_set(self, d, cands, i, chosen, nr0, pu, classes, plain_n, slots, base):
    if self.rule4_mode == 'single':
        return _find_single(self, d, cands, nr0, pu, classes, plain_n, slots, base)
    if i == len(cands):""")
rep("Model.find_set = _find_set","Model.find_set = _find_set\nModel.rule4_mode = 'all'")
rep("                cands = []\n                for pk, run in x['run'].items():\n                    if pk in pu:\n                        continue\n",
    "                cands = []\n                exp_pks = {(self.adv[a]['ecosystem'], self.adv[a]['package']) for (dd, a) in self.exp if dd == d}\n                for pk, run in x['run'].items():\n                    if pk in pu or (self.rule4_mode == 'single' and pk not in exp_pks):\n                        continue\n")
open('oracle3.py','w').write(src)

# ---- fullsize3 ----
fs=open('fullsize2.py').read()
def r2(old,new):
    global fs
    assert old in fs, old[:50]
    fs=fs.replace(old,new,1)
fs=fs.replace('oracle2 as O','oracle3 as O').replace('Stage-2 full-size','Stage-3 full-size').replace('fullsize2.py','fullsize3.py')
r2("class Full(O.Runner):","O.Model.rule4_mode = os.environ.get('RULE4', 'single')\n\nclass Full(O.Runner):")
r2("""    def release(self, pk, v, day):
        body = self.with_eco(pk, {'package': pk[1], 'version': v, 'day': day})""",
"""    def mkreq(self, pk, maxn=10):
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
            body['requires'] = self.mkreq(pk)""")
r2("""            while len(self.allv[pk]) < 20 and tries < 200:
                tries += 1; self.release(pk, self.ver(pk[0], rng), 0)
            nrel += len(self.allv[pk])""","""            while len(self.allv[pk]) < 8 and tries < 200:
                tries += 1; self.release(pk, self.ver(pk[0], rng), 0)
            nrel += len(self.allv[pk])
        for pk in self.pkgs:
            tries = 0; n0 = len(self.allv[pk])
            while len(self.allv[pk]) < 20 and tries < 200:
                tries += 1; self.release(pk, self.ver(pk[0], rng), 0, req=True)
            nrel += len(self.allv[pk]) - n0""")
r2("pk = rng.choice(self.pkgs); before = len(self.allv[pk]); self.release(pk, self.ver(pk[0], rng), day);","pk = rng.choice(self.pkgs); before = len(self.allv[pk]); self.release(pk, self.ver(pk[0], rng), day, req=rng.random() < .8);")
r2("            if day % 15 == 0:\n                self.check_exposures(None, None, None); self.check_reads(full=False)",
   "            if day % 15 == 0:\n                self.check_exposures(None, None, None); self.check_reads(full=False)\n                if day % 45 == 0: self.check_asof()")
fs=fs.replace("self.check_reads(full=True); print('after import reads OK')","self.check_reads(full=True); print('after import reads OK')\n        for a in (0, 1, 90, 179, 180): self.check_exposures(None, None, None, a)\n        print('as_of sweep after import OK')")
open('fullsize3.py','w').write(fs)
