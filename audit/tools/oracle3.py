"""Auditor oracle for Exposure stage 3 (requires, via, as_of history, rule 3 sentence, rule 4 sets).
Built on oracle2 (stage 2).  as_of answers are worked out from scratch by replaying the accepted
requests with day <= as_of.

Independent model written from the specification only (versions: vers.py).  The
service's answers are compared with the model's on long random sequences that
mix every request and read, with repeats of earlier requests and optional
restarts.  Plans are checked against rules 3 and 4 (slots), not a fixed answer.

usage: python oracle2.py --url http://127.0.0.1:18400 --seed 1 --steps 3000
         [--restart-cmd 'docker restart auditor-s2'] [--restart-every 700]
         [--teams 3 --deps 12 --pkgs 4 --check-every 25]
"""
import os, argparse, functools, json, random, re, subprocess, sys, time
import httpx
import vers

ECOS = vers.ECOS
PKG = re.compile(r'[a-z0-9][a-z0-9-]{0,63}', re.ASCII)
IDP = re.compile(r'[A-Za-z0-9_.:-]{1,64}', re.ASCII)


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def valid_pkg(s):
    return isinstance(s, str) and PKG.fullmatch(s) is not None


def valid_id(s):
    return isinstance(s, str) and IDP.fullmatch(s) is not None


def valid_day(d):
    return is_int(d) and d >= 0


def sla(sev):
    return 7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180


def keys_exact(d, keys):
    return isinstance(d, dict) and set(d) == set(keys)


def eco_of(b):
    """-> ecosystem or None when the body's value is invalid; absent means plain"""
    if 'ecosystem' not in b:
        return 'plain'
    e = b['ecosystem']
    return e if isinstance(e, str) and e in ECOS else None


@functools.lru_cache(maxsize=None)
def _pvc(eco, s):
    return vers.parse(eco, s)
def pv(eco, s):
    return _pvc(eco, s) if isinstance(s, str) else None


def cmpv(eco, a, b):
    return vers.cmp(eco, pv(eco, a), pv(eco, b))


def in_range(eco, v, r):
    if r['introduced'] is not None and cmpv(eco, v, r['introduced']) < 0:
        return False
    if r['fixed'] is not None and not cmpv(eco, v, r['fixed']) < 0:
        return False
    return True


def in_any(eco, v, ranges):
    return any(in_range(eco, v, r) for r in ranges)


class Model:
    def __init__(self, reset):
        self.reset(reset)

    def reset(self, body):
        self.teams = {t['team_id']: t['token'] for t in body['teams']}
        self.tok = {}
        for t in body['teams']:
            self.tok[t['token']] = ('team', t['team_id'])
        self.tok[body['feed_token']] = ('feed',)
        self.tok[body['scanner_token']] = ('scanner',)
        self.tok[body['ops_token']] = ('ops',)
        self.held = set(self.tok)
        self.deps = {}
        for d in body['deployments']:
            self.deps[d['deployment_id']] = dict(team_id=d['team_id'], criticality=d['criticality'],
                                                 windows=list(d['windows']), run={}, last_scan=None, freezes=[])
        self.rel = {}      # (eco, pkg) -> {canon key: text as released}
        self.yanked = set()  # (eco, pkg, canon)
        self.adv = {}
        self.exp = {}
        self.plans = {}
        self.day = 0
        self.idem = {}
        self.accepted = []
        self.relreq = {}
        self.hist = []
        self.reset_body = body
        self._rc = {}

    def canon(self, eco, text):
        return pv(eco, text)

    def released_text(self, pk, text):
        return self.rel.get(pk, {}).get(self.canon(pk[0], text))

    def exposure_view(self, k):
        d, a = k
        e = self.exp[k]
        adv = self.adv[a]
        pk = (adv['ecosystem'], adv['package'])
        return {"deployment_id": d, "advisory_id": a, "ecosystem": pk[0], "package": adv['package'],
                "version": self.deps[d]['run'][pk], "via": self.via(d, pk), "opened_day": e['opened_day'],
                "fix_by": e['fix_by'], "exploited": adv['exploited_day'] is not None,
                "overdue": self.day > e['fix_by']}

    def weight(self, k, day):
        d, a = k
        adv = self.adv[a]
        w = self.deps[d]['criticality'] * adv['severity']
        if adv['exploited_day'] is not None and adv['exploited_day'] <= day:
            w *= 10
        if day > self.exp[k]['fix_by']:
            w *= 5
        return w

    def summary(self):
        ks = list(self.exp)
        return {"day": self.day, "open_exposures": len(ks),
                "overdue": sum(1 for k in ks if self.day > self.exp[k]['fix_by']),
                "exploited_open": sum(1 for k in ks if self.adv[k[1]]['exploited_day'] is not None),
                "risk": sum(self.weight(k, self.day) for k in ks)}

    def dep_view(self, d):
        x = self.deps[d]
        return {"deployment_id": d, "team_id": x['team_id'], "criticality": x['criticality'],
                "windows": x['windows'],
                "packages": [{"ecosystem": e, "package": p, "version": x['run'][(e, p)]} for (e, p) in sorted(x['run'])],
                "last_scan_day": x['last_scan']}

    def adv_view(self, a):
        x = self.adv[a]
        return {"advisory_id": a, "ecosystem": x['ecosystem'], "package": x['package'], "ranges": x['ranges'],
                "severity": x['severity'], "likelihood": x['likelihood'],
                "published_day": x['published_day'], "exploited_day": x['exploited_day']}

    def holds(self, d, a):
        adv = self.adv[a]
        pk = (adv['ecosystem'], adv['package'])
        v = self.deps[d]['run'].get(pk)
        return v is not None and in_any(adv['ecosystem'], v, adv['ranges'])

    def refresh_dep(self, d, day):
        for a in self.adv:
            h = self.holds(d, a)
            k = (d, a)
            if h and k not in self.exp:
                self.exp[k] = dict(opened_day=day, fix_by=day + sla(self.adv[a]['severity']))
            elif not h and k in self.exp:
                del self.exp[k]

    def reqs_of(self, pk, ver):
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

    def exposures_sorted(self, team=None, dep=None, eco=None):
        ks = sorted(self.exp)
        if team is not None:
            ks = [k for k in ks if self.deps[k[0]]['team_id'] == team]
        if dep is not None:
            ks = [k for k in ks if k[0] == dep]
        if eco is not None:
            ks = [k for k in ks if self.adv[k[1]]['ecosystem'] == eco]
        return ks

    def frozen(self, d, day):
        return any(f <= day <= u for f, u in self.deps[d]['freezes'])

    # ---------- plan rules (3 and 4 with slots) ----------
    def check_plan(self, day, slots, ups):
        errs = []
        seen = set()
        classes = set()
        plain_n = 0
        byd = {}
        for u in ups:
            if not keys_exact(u, ['deployment_id', 'ecosystem', 'package', 'version']):
                return ['bad upgrade shape %r' % (u,)]
            d, e, p, v = u['deployment_id'], u['ecosystem'], u['package'], u['version']
            pk = (e, p)
            if d not in self.deps:
                errs.append('unknown deployment %s' % d); continue
            if e not in ECOS:
                errs.append('bad ecosystem'); continue
            if (d, pk) in seen:
                errs.append('two upgrades for %s/%s' % (d, pk))
            seen.add((d, pk))
            if day % 7 not in self.deps[d]['windows']:
                errs.append('%s not in window on day %d' % (d, day))
            if self.frozen(d, day):
                errs.append('%s frozen on day %d' % (d, day))
            run = self.deps[d]['run'].get(pk)
            if run is None:
                errs.append('%s does not run %s' % (d, pk)); continue
            if pv(e, v) is None or self.released_text(pk, v) != v:
                errs.append('%s %s not released (or not as released)' % (pk, v)); continue
            if (e, p, self.canon(e, v)) in self.yanked:
                errs.append('%s %s is yanked' % (pk, v))
            if not cmpv(e, v, run) > 0:
                errs.append('%s %s not newer than %s' % (pk, v, run))
            byd.setdefault(d, {})[pk] = v
            if e == 'plain':
                plain_n += 1
            else:
                classes.add((e, p, self.canon(e, v)))
        used = plain_n + len(classes)
        if not errs:
            for d, pu in byd.items():
                nr = dict(self.deps[d]['run'])
                nr.update(pu)
                if not self.rule3_ok(nr, set(pu)):
                    errs.append('%s: requirement of or on an upgraded package does not hold after the plan' % d)
        if used > slots:
            errs.append('%d slots used > slots %d' % (used, slots))
        if used < slots and not errs and not os.environ.get('ORACLE_FAST'):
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
                exp_pks = {(self.adv[a]['ecosystem'], self.adv[a]['package']) for (dd, a) in self.exp if dd == d}
                for pk, run in x['run'].items():
                    if pk in pu or (self.rule4_mode == 'single' and pk not in exp_pks):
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
        return errs


def _find_single(self, d, cands, nr0, pu, classes, plain_n, slots, base):
    """sound but incomplete rule-4 check for full size: single extra upgrade (plus nothing else)"""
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
Model.rule4_mode = 'all'


# ---------- request validation (body only) ----------

def v_version(eco, s):
    return pv(eco, s) is not None


def v_requires(e, own, rq):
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
            and ('requires' not in b or v_requires(e, b['package'], b['requires'])))


def keys_exact_opt(d, req, opt):
    return isinstance(d, dict) and set(req) <= set(d) <= set(req) | set(opt)


def v_range(e, r):
    if not keys_exact(r, ['introduced', 'fixed']):
        return False
    for k in r:
        if r[k] is not None and not v_version(e, r[k]):
            return False
    if r['introduced'] is not None and r['fixed'] is not None and not cmpv(e, r['introduced'], r['fixed']) < 0:
        return False
    return True


def v_adv(b):
    if not keys_exact_opt(b, ['advisory_id', 'package', 'ranges', 'severity', 'likelihood', 'day'], ['ecosystem']):
        return False
    e = eco_of(b)
    return (e is not None and valid_id(b['advisory_id']) and valid_pkg(b['package'])
            and isinstance(b['ranges'], list) and 1 <= len(b['ranges']) <= 10 and all(v_range(e, r) for r in b['ranges'])
            and is_int(b['severity']) and 0 <= b['severity'] <= 100
            and is_int(b['likelihood']) and 0 <= b['likelihood'] <= 1000 and valid_day(b['day']))


def v_exploited(b):
    return keys_exact(b, ['day']) and valid_day(b['day'])


def v_scan(b):
    if not (keys_exact(b, ['day', 'packages']) and valid_day(b['day']) and isinstance(b['packages'], list)):
        return False
    names = []
    for p in b['packages']:
        if not keys_exact_opt(p, ['package', 'version'], ['ecosystem']):
            return False
        e = eco_of(p)
        if e is None or not (valid_pkg(p['package']) and v_version(e, p['version'])):
            return False
        names.append((e, p['package']))
    return len(set(names)) == len(names)


def v_windows(w):
    return isinstance(w, list) and len(w) >= 1 and all(is_int(x) and 0 <= x <= 6 for x in w) and len(set(w)) == len(w)


def v_change(b):
    if not isinstance(b, dict) or not set(b) <= {'day', 'criticality', 'windows'} or 'day' not in b:
        return False
    if not (set(b) & {'criticality', 'windows'}) or not valid_day(b['day']):
        return False
    if 'criticality' in b and not (is_int(b['criticality']) and 1 <= b['criticality'] <= 5):
        return False
    if 'windows' in b and not v_windows(b['windows']):
        return False
    return True


def v_plan(b):
    return keys_exact(b, ['day', 'slots']) and valid_day(b['day']) and is_int(b['slots']) and 0 <= b['slots'] <= 1000


def v_yank(b):
    if not keys_exact_opt(b, ['package', 'version', 'day'], ['ecosystem']):
        return False
    e = eco_of(b)
    return e is not None and valid_pkg(b['package']) and v_version(e, b['version']) and valid_day(b['day'])


def v_freeze(b):
    if not keys_exact(b, ['deployment_id', 'from', 'until', 'day']):
        return False
    return (valid_id(b['deployment_id']) and valid_day(b['day']) and is_int(b['from']) and is_int(b['until'])
            and b['from'] >= b['day'] and b['until'] >= b['from'])


def v_token(b):
    if not isinstance(b, dict) or 'day' not in b or 'token' not in b:
        return False
    if not valid_day(b['day']) or not isinstance(b['token'], str) or b['token'] == '':
        return False
    sel = [k for k in ('team_id', 'feed', 'scanner', 'role') if k in b]
    if len(sel) != 1 or set(b) != {'day', 'token', sel[0]}:
        return False
    if sel[0] == 'team_id':
        return isinstance(b['team_id'], str) and valid_id(b['team_id'])
    if sel[0] == 'role':
        return b['role'] in ('feed', 'scanner') and isinstance(b['role'], str)
    return b[sel[0]] is True


def token_caller(b):
    if 'team_id' in b:
        return ('team', b['team_id'])
    if 'role' in b:
        return (b['role'],)
    return ('feed',) if 'feed' in b else ('scanner',)


def spell_variants(eco, s, rng):
    """texts that are the same version as s (for tests of 'same version')"""
    cands = []
    if eco == 'wren':
        cands = [s + ('+' if '+' not in s else '.') + 'b%d' % rng.randint(0, 9) , s.split('+')[0] + '+001']
    elif eco == 'heron':
        cands = ['0!' + s if '!' not in s else s, s.replace('rc', '.0rc') if 'rc' in s else s]
        m = re.match(r'^((?:\d+!)?)(\d+(?:\.\d+)*)(.*)$', s)
        if m:
            cands.append(m.group(1) + m.group(2) + '.0' + m.group(3))
            cands.append(m.group(1) + m.group(2) + '.0.0' + m.group(3))
    elif eco == 'crane':
        cands = ['0:' + s if ':' not in s else s, s + '-0' if '-' not in s else s, s + '-00' if '-' not in s else s]
        cands.append(re.sub(r'(?<![0-9])([1-9][0-9]{0,6})(?![0-9])', lambda m: '0' + m.group(1), s, count=1))
    out = []
    p0 = pv(eco, s)
    for c in cands:
        pc = pv(eco, c)
        if pc is not None and c != s and vers.cmp(eco, pc, p0) == 0:
            out.append(c)
    return out


class Runner:
    def __init__(self, a):
        self.a = a
        self.rng = random.Random(a.seed)
        self.http = httpx.Client(base_url=a.url, timeout=10)
        self.n = 0
        self.log = []
        self.nreq = 0
        self.mixes = {}
        self.stat = {}

    def call(self, method, path, token=None, body=None, key=None, raw=None):
        h = {}
        if token is not None:
            h['Authorization'] = 'Bearer ' + token
        if key is not None:
            h['Idempotency-Key'] = key
        kw = {}
        if raw is not None:
            kw['content'] = raw
            h['Content-Type'] = 'application/json'
        elif body is not None:
            kw['json'] = body
        t = time.time()
        r = self.http.request(method, path, headers=h, **kw)
        dt = time.time() - t
        self.nreq += 1
        if dt > 0.5:
            print('NOTE slow %.2fs %s %s' % (dt, method, path))
        try:
            j = r.json() if r.content else None
        except Exception:
            j = {'_raw': r.text[:200]}
        self.log.append((method, path, body, key, r.status_code, j))
        self.log = self.log[-30:]
        if method == 'POST':
            code = j['error']['code'] if isinstance(j, dict) and 'error' in j else ''
            kk = (path.split('/')[1], r.status_code, code)
            self.stat[kk] = self.stat.get(kk, 0) + 1
        return r.status_code, j

    def fail(self, what, exp, got):
        print('MISMATCH', what)
        print('  expected', json.dumps(exp)[:700])
        print('  got     ', json.dumps(got)[:700])
        print('  last requests:')
        for x in self.log[-8:]:
            print('   ', json.dumps(x)[:300])
        sys.exit(1)

    def err(self, status, code):
        return status, {'error': {'code': code}}

    def same_err(self, exp, got, what):
        st, j = got
        if st != exp[0] or not isinstance(j, dict) or 'error' not in j or not isinstance(j['error'], dict) \
                or j['error'].get('code') != exp[1]['error']['code'] or not isinstance(j['error'].get('message'), str):
            self.fail(what, exp, got)

    # ----- setup -----
    def setup(self):
        a = self.a
        rng = self.rng
        teams = [{'team_id': 't%d' % i, 'token': 'tt%d' % i} for i in range(a.teams)]
        ids = ['d1', 'd1-x', 'd1.y', 'D1', 'd10', 'd2', 'd_3', 'd:4', 'd-5', 'dep6', 'dep7', 'a', 'b', 'Z9']
        deps = []
        for i in range(a.deps):
            did = ids[i] if i < len(ids) else 'dx%d' % i
            deps.append({'deployment_id': did, 'team_id': rng.choice(teams)['team_id'],
                         'criticality': rng.randint(1, 5),
                         'windows': rng.sample(range(7), rng.randint(1, 5))})
        self.reset_body = {'teams': teams, 'deployments': deps, 'feed_token': 'tfeed', 'scanner_token': 'tscan', 'ops_token': 'tops'}
        st, _ = self.call('POST', '/_test/reset', body=self.reset_body)
        if st != 204:
            self.fail('reset', 204, st)
        self.m = Model(self.reset_body)
        names = ['libz', 'a-b', 'q1', 'p0'][:max(2, a.pkgs)]
        self.pkgs = [(e, n) for e in ECOS for n in names] + [('plain', 'lib-z')]
        # version classes per ecosystem, each with spellings
        self.cls = {}
        for e in ECOS:
            seen = {}
            tries = 0
            while len(seen) < 9 and tries < 500:
                tries += 1
                s = vers.rnd(e, rng)
                p = pv(e, s)
                if p is None or len(s) > 40:
                    continue
                if any(vers.cmp(e, p, q) == 0 for q in seen.values()):
                    continue
                seen[s] = p
            lst = []
            for s in seen:
                sp = [s] + spell_variants(e, s, rng)[:2]
                lst.append(sp)
            lst.sort(key=lambda sp: __import__('functools').cmp_to_key(lambda x, y: vers.cmp(e, pv(e, x), pv(e, y)))(sp[0]))
            self.cls[e] = lst
        self.keyn = 0

    def token_of(self, caller):
        for t, c in self.m.tok.items():
            if c == caller:
                return t
        return None

    def do_post(self, caller_name, path, body, ep, key=None, token_override=None, pathid=None):
        m = self.m
        key = key if key is not None else self.fresh_key()
        token = token_override if token_override is not None else (self.token_of(caller_name) if caller_name else None)
        allowed = {'release': ('feed',), 'advisory': ('feed',), 'exploited': ('feed',), 'scan': ('scanner',),
                   'change': ('ops',), 'token': ('ops',), 'plan': ('ops',), 'yank': ('feed',),
                   'freeze': ('team', 'ops')}[ep]
        got = self.call('POST', path, token, body, key)
        caller = m.tok.get(token) if token is not None else None
        if caller is None:
            return self.same_err(self.err(401, 'unauthenticated'), got, 'unauth ' + path)
        if caller[0] not in allowed:
            return self.same_err(self.err(403, 'forbidden'), got, 'forbidden ' + path)
        if ep in ('scan', 'change') and pathid not in m.deps:
            return self.same_err(self.err(404, 'not_found'), got, 'path dep')
        if ep == 'exploited' and pathid not in m.adv:
            return self.same_err(self.err(404, 'not_found'), got, 'path adv')
        keyok = isinstance(key, str) and 1 <= len(key) <= 200
        valid = {'release': v_release, 'advisory': v_adv, 'exploited': v_exploited, 'scan': v_scan,
                 'change': v_change, 'plan': v_plan, 'token': v_token, 'yank': v_yank, 'freeze': v_freeze}[ep](body)
        if not keyok or not valid:
            return self.same_err(self.err(422, 'validation_failed'), got, 'validation %s %s' % (path, json.dumps(body)[:300]))
        ck = (caller, key)
        canon = json.dumps(body, sort_keys=True)
        if ck in m.idem:
            p0, c0, st0, r0 = m.idem[ck]
            if p0 == path and c0 == canon:
                if got != (st0, r0):
                    self.fail('replay %s' % path, (st0, r0), got)
                return got
            return self.same_err(self.err(409, 'idempotency_key_reuse'), got, 'key reuse')

        def refuse(code, st=409):
            e = self.err(st, code)
            m.idem[ck] = (path, canon, e[0], got[1])
            self.same_err(e, got, '%s %s' % (code, path))
            m.idem[ck] = (path, canon, got[0], got[1])
            return got
        day = body['day']
        if day < m.day:
            return refuse('stale_time')
        return self.apply(ep, body, pathid, got, ck, path, canon, refuse, caller)

    def done(self, ck, path, canon, got, exp_status, exp_body, day):
        m = self.m
        if got[0] != exp_status or got[1] != exp_body:
            self.fail('response %s' % path, (exp_status, exp_body), got)
        m.idem[ck] = (path, canon, got[0], got[1])
        m.day = max(m.day, day)

    def apply(self, ep, b, pathid, got, ck, path, canon, refuse, caller):
        m = self.m
        day = b['day']
        if ep == 'release':
            e = eco_of(b)
            pk = (e, b['package'])
            if m.released_text(pk, b['version']) is not None:
                return refuse('already_released')
            m.rel.setdefault(pk, {})[m.canon(e, b['version'])] = b['version']
            m.relreq[(e, b['package'], m.canon(e, b['version']))] = b.get('requires', [])
            self.done(ck, path, canon, got, 201, {'release': {'ecosystem': e, 'package': b['package'], 'version': b['version'], 'day': day, 'requires': b.get('requires', [])}}, day)
        elif ep == 'yank':
            e = eco_of(b)
            pk = (e, b['package'])
            txt = m.released_text(pk, b['version'])
            if txt is None:
                return refuse('unknown_release')
            c = m.canon(e, b['version'])
            if (e, b['package'], c) in m.yanked:
                return refuse('already_yanked')
            m.yanked.add((e, b['package'], c))
            self.done(ck, path, canon, got, 200, {'yank': {'ecosystem': e, 'package': b['package'], 'version': txt, 'day': day}}, day)
        elif ep == 'freeze':
            dep = b['deployment_id']
            if dep not in m.deps or (caller[0] == 'team' and m.deps[dep]['team_id'] != caller[1]):
                return refuse('not_found', 404)
            m.deps[dep]['freezes'].append((b['from'], b['until']))
            self.done(ck, path, canon, got, 201, {'freeze': {'deployment_id': dep, 'from': b['from'], 'until': b['until'], 'day': day}}, day)
        elif ep == 'advisory':
            if b['advisory_id'] in m.adv:
                return refuse('already_exists')
            a = b['advisory_id']
            m.adv[a] = dict(ecosystem=eco_of(b), package=b['package'], ranges=b['ranges'], severity=b['severity'],
                            likelihood=b['likelihood'], published_day=day, exploited_day=None)
            for d in m.deps:
                if m.holds(d, a):
                    m.exp[(d, a)] = dict(opened_day=day, fix_by=day + sla(b['severity']))
            self.done(ck, path, canon, got, 201, {'advisory': m.adv_view(a)}, day)
        elif ep == 'exploited':
            if m.adv[pathid]['exploited_day'] is not None:
                return refuse('already_exploited')
            m.adv[pathid]['exploited_day'] = day
            self.done(ck, path, canon, got, 200, {'advisory': m.adv_view(pathid)}, day)
        elif ep == 'scan':
            for p in b['packages']:
                if m.released_text((eco_of(p), p['package']), p['version']) is None:
                    return refuse('unknown_release')
            x = m.deps[pathid]
            x['run'] = {(eco_of(p), p['package']): p['version'] for p in b['packages']}
            x['last_scan'] = day
            m.refresh_dep(pathid, day)
            self.done(ck, path, canon, got, 200, {'deployment': m.dep_view(pathid)}, day)
        elif ep == 'change':
            x = m.deps[pathid]
            if 'criticality' in b:
                x['criticality'] = b['criticality']
            if 'windows' in b:
                x['windows'] = list(b['windows'])
            self.done(ck, path, canon, got, 200, {'deployment': m.dep_view(pathid)}, day)
        elif ep == 'token':
            if 'team_id' in b and b['team_id'] not in m.teams:
                return refuse('not_found', 404)
            if b['token'] in m.held:
                return refuse('token_taken')
            c = token_caller(b)
            for t in [t for t, cc in m.tok.items() if cc == c]:
                del m.tok[t]
            m.tok[b['token']] = c
            m.held.add(b['token'])
            desig = {k: v for k, v in b.items() if k not in ('token', 'day')}
            desig['day'] = day
            self.done(ck, path, canon, got, 200, {'token': desig}, day)
        elif ep == 'plan':
            if day in m.plans:
                return refuse('already_planned')
            if got[0] != 201 or not isinstance(got[1], dict) or set(got[1]) != {'plan'}:
                self.fail('plan', 201, got)
            pl = got[1]['plan']
            if not keys_exact(pl, ['day', 'slots', 'upgrades']) or pl['day'] != day or pl['slots'] != b['slots'] \
                    or not isinstance(pl['upgrades'], list):
                self.fail('plan shape', 'day/slots/upgrades', got)
            errs = m.check_plan(day, b['slots'], pl['upgrades'])
            if errs:
                self.fail('plan rules: ' + '; '.join(errs[:3]), 'valid plan', got)
            m.plans[day] = pl
            m.idem[ck] = (path, canon, got[0], got[1])
            m.day = max(m.day, day)
            self.last_plan = pl
        m.accepted.append((ep, path, b))
        if ep in ('release', 'advisory', 'exploited', 'scan', 'change'):
            m.hist.append((ep, b, pathid))
        return got

    def fresh_key(self):
        self.keyn += 1
        return 'k%d-%d' % (self.a.seed, self.keyn)

    # ----- reads -----
    def get(self, path, caller=None, token=None, params=None):
        t = token if token is not None else self.token_of(caller)
        h = {'Authorization': 'Bearer ' + t} if t else {}
        r = self.http.get(path, headers=h, params=params)
        self.nreq += 1
        try:
            j = r.json()
        except Exception:
            j = {'_raw': r.text[:200]}
        self.log.append(('GET', path + str(params or ''), None, None, r.status_code, j))
        self.log = self.log[-30:]
        return r.status_code, j

    def check_reads(self, full=False):
        m = self.m
        got = self.get('/summary', ('ops',))
        if got != (200, m.summary()):
            self.fail('summary', m.summary(), got)
        for d in (list(m.deps) if full else self.rng.sample(list(m.deps), min(3, len(m.deps)))):
            got = self.get('/deployments/' + d, ('ops',))
            if got != (200, {'deployment': m.dep_view(d)}):
                self.fail('deployment ' + d, m.dep_view(d), got)
            tc = ('team', m.deps[d]['team_id'])
            got = self.get('/deployments/' + d, tc)
            if got != (200, {'deployment': m.dep_view(d)}):
                self.fail('team deployment ' + d, m.dep_view(d), got)
            for other in m.teams:
                if other != m.deps[d]['team_id']:
                    got = self.get('/deployments/' + d, ('team', other))
                    self.same_err(self.err(404, 'not_found'), got, 'other team deployment')
                    break
        for a in (list(m.adv) if full else self.rng.sample(list(m.adv), min(3, len(m.adv)))):
            got = self.get('/advisories/' + a, ('ops',))
            if got != (200, {'advisory': m.adv_view(a)}):
                self.fail('advisory ' + a, m.adv_view(a), got)
        self.check_exposures(None, None, None)
        for e in (ECOS if full else [self.rng.choice(ECOS)]):
            self.check_exposures(None, None, e)
        t = self.rng.choice(list(m.teams))
        self.check_exposures(t, None, self.rng.choice([None, None] + list(ECOS)))
        d = self.rng.choice(list(m.deps))
        self.check_exposures(m.deps[d]['team_id'] if self.rng.random() < .5 else None, d, self.rng.choice([None] + list(ECOS)))
        for _ in range(3 if full else 1):
            self.check_asof()

    def check_asof(self):
        m, r = self.m, self.rng
        a = r.choice([0, m.day, r.randint(0, m.day), r.randint(0, m.day), max(0, m.day - 1)])
        rm = m.replay(a)
        got = self.get('/summary', ('ops',), params={'as_of': a})
        if got != (200, rm.summary()):
            self.fail('summary as_of=%d' % a, rm.summary(), got)
        for d in r.sample(list(m.deps), min(3, len(m.deps))):
            for tc in (('ops',), ('team', m.deps[d]['team_id'])):
                got = self.get('/deployments/' + d, tc, params={'as_of': a})
                if got != (200, {'deployment': rm.dep_view(d)}):
                    self.fail('deployment %s as_of=%d' % (d, a), rm.dep_view(d), got)
        self.check_exposures(None, None, None, a)
        self.check_exposures(None, None, r.choice(ECOS), a)
        t = r.choice(list(m.teams))
        self.check_exposures(t, None, None, a)
        d = r.choice(list(m.deps))
        self.check_exposures(None, d, None, a)

    def check_exposures(self, team, dep, eco, asof=None):
        m = self.m if asof is None else self.m.replay(asof)
        exp_all = m.exposures_sorted(team, dep, eco)
        caller = ('team', team) if team else ('ops',)
        limit = self.rng.choice([1, 2, 3, 5, 7, 100, 500]) if len(exp_all) < 300 else self.rng.choice([97, 100, 333, 500])
        after = None
        out = []
        for _ in range(100000):
            params = {'limit': limit}
            if dep:
                params['deployment_id'] = dep
            if eco:
                params['ecosystem'] = eco
            if after:
                params['after'] = after
            if asof is not None:
                params['as_of'] = asof
            st, j = self.get('/exposures', caller, params=params)
            if st != 200:
                self.fail('exposures status', 200, (st, j))
            if not keys_exact(j, ['exposures', 'has_more']):
                self.fail('exposures shape', 'exposures+has_more', (st, j))
            out += j['exposures']
            if not j['has_more']:
                break
            if not j['exposures']:
                self.fail('has_more with empty page', 'no', (st, j))
            last = j['exposures'][-1]
            after = last['deployment_id'] + '/' + last['advisory_id']
        exp = [m.exposure_view(k) for k in exp_all]
        if out != exp:
            for i, (x, y) in enumerate(zip(out + [None], exp + [None])):
                if x != y:
                    self.fail('exposure list team=%s dep=%s eco=%s at %d (limit %d)' % (team, dep, eco, i, limit), y, x)
        if not dep and not team:
            params = {'ecosystem': eco} if eco else {}
            if asof is not None:
                params['as_of'] = asof
            st, j = self.get('/exposures', ('ops',), params=params or None)
            e100 = exp[:100]
            if st != 200 or j['exposures'] != e100 or j['has_more'] != (len(exp) > 100):
                self.fail('default limit', (len(e100), len(exp) > 100), (st, len(j.get('exposures', []))))

    # ----- generators -----
    def day_next(self):
        m = self.m
        r = self.rng.random()
        if r < .04 and m.day > 0:
            return max(0, m.day - self.rng.randint(1, 5))
        if r < .55:
            return m.day
        if r < .93:
            return m.day + self.rng.randint(1, 3)
        return m.day + self.rng.randint(4, 40)

    def pick_text(self, e, cls_i=None):
        c = self.rng.choice(self.cls[e]) if cls_i is None else self.cls[e][cls_i]
        return self.rng.choice(c)

    def with_eco(self, pk, body):
        if pk[0] != 'plain' or self.rng.random() < .4:
            body['ecosystem'] = pk[0]
        return body

    def rand_range(self, e):
        v = self.cls[e]
        i = self.rng.random()
        t = lambda c: self.rng.choice(c)
        if i < .15:
            return {'introduced': None, 'fixed': t(self.rng.choice(v))}
        if i < .3:
            return {'introduced': t(self.rng.choice(v)), 'fixed': None}
        if i < .35:
            return {'introduced': None, 'fixed': None}
        a, b = sorted(self.rng.sample(range(len(v)), 2))
        r = {'introduced': t(v[a]), 'fixed': t(v[b])}
        if self.rng.random() < .04 and len(v[a]) > 1:  # same version, another spelling: must be 422
            r = {'introduced': v[a][0], 'fixed': v[a][1]}
        return r

    BAD_ECO = [None, '', 'Heron', 'plain ', 'cran', 5, True, ['plain'], {}]

    def mutate(self, body):
        r = self.rng
        if not isinstance(body, dict) or r.random() > .14:
            return body
        b = json.loads(json.dumps(body))
        k = r.choice(list(b))
        c = r.randint(0, 9)
        if c == 0:
            del b[k]
        elif c == 1:
            b['extra'] = 1
        elif c == 2:
            b[k] = None
        elif c == 3:
            b[k] = '1.0'
        elif c == 4:
            b[k] = -1 if (k in ('day', 'from', 'until') or r.random() < .5) else 1000000
        elif c == 5:
            b[k] = 75.0 if r.random() < .5 else True
        elif c == 6:
            b[k] = [] if r.random() < .5 else {}
        elif c == 7:
            b['ecosystem'] = r.choice(self.BAD_ECO)
        elif c == 8 and 'version' in b:
            e = b.get('ecosystem', 'plain')
            e = e if isinstance(e, str) and e in ECOS else 'plain'
            b['version'] = r.choice(vers.INVALID[e] + vers.VALID[e] + ['1.0.0-' + 'a' * 58, '1.0.0-' + 'a' * 59, '1.0.0-' + 'a' * 60])
        else:
            if 'packages' in b and b['packages']:
                b['packages'][0]['ecosystem'] = r.choice(self.BAD_ECO + ['wren', 'heron'])
            else:
                b['ecosystem'] = r.choice(self.BAD_ECO)
        return b

    def step(self):
        m, r = self.m, self.rng
        kind = r.choices(['release', 'advisory', 'exploited', 'scan', 'change', 'plan', 'token', 'replay', 'misc', 'yank', 'freeze'],
                         [14, 12, 4, 24, 5, 9, 2, 7, 3, 5, 5])[0]
        day = self.day_next()
        self.mixes[kind] = self.mixes.get(kind, 0) + 1
        if kind == 'release':
            pk = r.choice(self.pkgs)
            body = self.with_eco(pk, {'package': pk[1], 'version': self.pick_text(pk[0]), 'day': day})
            if r.random() < .6:
                body['requires'] = self.gen_requires(pk)
            self.do_post(('feed',), '/releases', self.mutate(body), 'release')
        elif kind == 'yank':
            pk = r.choice(self.pkgs)
            rel = list(m.rel.get(pk, {}).values())
            txt = r.choice(rel) if rel and r.random() < .85 else self.pick_text(pk[0])
            if rel and r.random() < .3:
                alts = spell_variants(pk[0], txt, r)
                if alts:
                    txt = r.choice(alts)
            body = self.with_eco(pk, {'package': pk[1], 'version': txt, 'day': day})
            self.do_post(('feed',), '/yanks', self.mutate(body), 'yank')
        elif kind == 'freeze':
            dep = r.choice(list(m.deps) + (['nodep'] if r.random() < .05 else []))
            fr = day + r.choice([0, 0, 1, 2, 3, 5, 9])
            body = {'deployment_id': dep, 'from': fr, 'until': fr + r.choice([0, 0, 1, 3, 6, 14]), 'day': day}
            c = ('ops',) if r.random() < .4 else ('team', m.deps[dep]['team_id'] if dep in m.deps and r.random() < .8 else r.choice(list(m.teams)))
            self.do_post(c, '/freezes', self.mutate(body), 'freeze')
        elif kind == 'advisory':
            pk = r.choice(self.pkgs)
            n = r.choice([1, 1, 1, 2, 3, 10])
            body = self.with_eco(pk, {'advisory_id': r.choice(['A%d' % r.randint(1, 40), 'a%d' % r.randint(1, 5), 'CVE-%d' % r.randint(1, 9)]),
                    'package': pk[1], 'ranges': [self.rand_range(pk[0]) for _ in range(n)],
                    'severity': r.choice([0, 39, 40, 69, 70, 89, 90, 100, r.randint(0, 100)]),
                    'likelihood': r.randint(0, 1000), 'day': day})
            self.do_post(('feed',), '/advisories', self.mutate(body), 'advisory')
        elif kind == 'exploited':
            a = r.choice(list(m.adv) + ['nope']) if m.adv else 'nope'
            self.do_post(('feed',), '/advisories/%s/exploited' % a, self.mutate({'day': day}), 'exploited', pathid=a)
        elif kind == 'scan':
            d = r.choice(list(m.deps) + (['nodep'] if r.random() < .02 else []))
            avail = []
            for pk in self.pkgs:
                for c, txt in m.rel.get(pk, {}).items():
                    avail.append((pk, txt))
            if r.random() < .15:
                pk = r.choice(self.pkgs)
                unrel = [t for c in self.cls[pk[0]] for t in c[:1] if m.released_text(pk, t) is None]
                avail.append((pk, r.choice(unrel) if unrel else self.pick_text(pk[0])))
            r.shuffle(avail)
            cur = m.deps.get(d, {'run': {}})['run']
            pk_l, seen = [], set()
            if r.random() < .5:
                for pk, v in cur.items():
                    if r.random() < .8:
                        if r.random() < .15:
                            alts = spell_variants(pk[0], v, r)
                            if alts:
                                v = r.choice(alts)
                        pk_l.append((pk, v)); seen.add(pk)
            for pk, v in avail[:r.randint(0, 6)]:
                if pk not in seen:
                    if r.random() < .15:
                        alts = spell_variants(pk[0], v, r)
                        if alts:
                            v = r.choice(alts)
                    pk_l.append((pk, v)); seen.add(pk)
            r.shuffle(pk_l)
            body = {'day': day, 'packages': [self.with_eco(pk, {'package': pk[1], 'version': v}) for pk, v in pk_l]}
            if r.random() < .03 and pk_l:
                dup = dict(body['packages'][0])
                if dup.get('ecosystem') == 'plain' or 'ecosystem' not in dup:
                    dup['ecosystem' if r.random() < .5 else 'x'] = 'plain'
                    if dup.get('x') is not None:
                        del dup['x']
                dup['version'] = dup['version']
                body['packages'].append(dup)
            self.do_post(('scanner',), '/deployments/%s/scans' % d, self.mutate(body), 'scan', pathid=d)
        elif kind == 'change':
            body = {'day': day}
            if r.random() < .6:
                body['criticality'] = r.randint(1, 5)
            if r.random() < .6 or len(body) == 1:
                body['windows'] = r.sample(range(7), r.randint(1, 7))
            d = r.choice(list(m.deps))
            self.do_post(('ops',), '/deployments/%s/changes' % d, self.mutate(body), 'change', pathid=d)
        elif kind == 'plan':
            body = {'day': day, 'slots': r.choice([0, 1, 2, 3, 4, 5, 10, 50, 1000])}
            self.last_plan = None
            self.do_post(('ops',), '/plans', self.mutate(body), 'plan')
            if self.last_plan and self.last_plan['upgrades'] and r.random() < .8:
                self.carry_out(self.last_plan)
        elif kind == 'token':
            c = r.choice([('team', r.choice(list(m.teams))), ('feed',), ('scanner',)])
            tk = r.choice(['new%d' % r.randint(1, 10000), r.choice(list(m.held))])
            body = {'token': tk, 'day': day}
            if c[0] == 'team':
                body['team_id'] = c[1] if r.random() > .05 else 'nosuchteam'
            elif r.random() < .5:
                body[c[0]] = True
            else:
                body['role'] = c[0]
            self.do_post(('ops',), '/tokens', self.mutate(body), 'token')
        elif kind == 'replay' and m.idem:
            (caller, key), (path, canon, st, resp) = r.choice(list(m.idem.items()))
            body = json.loads(canon)
            mode = r.random()
            ep = self.ep_of(path)
            pathid = path.split('/')[2] if path.count('/') >= 2 else None
            if mode < .7:
                self.do_post(caller, path, body, ep, key=key, pathid=pathid)
            elif mode < .85:
                body2 = dict(body)
                body2['day'] = body2.get('day', 0) + 1
                self.do_post(caller, path, body2, ep, key=key, pathid=pathid)
            else:
                other = '/plans' if ep != 'plan' else '/releases'
                oep = self.ep_of(other)
                self.do_post(caller, other, {'day': m.day, 'slots': 1} if oep == 'plan' else {'package': 'p0', 'version': '1.0.0', 'day': m.day}, oep, key=key)
        else:
            self.misc()

    def gen_requires(self, pk):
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

    def ep_of(self, path):
        if path == '/releases': return 'release'
        if path == '/yanks': return 'yank'
        if path == '/freezes': return 'freeze'
        if path == '/advisories': return 'advisory'
        if path.endswith('/exploited'): return 'exploited'
        if path.endswith('/scans'): return 'scan'
        if path.endswith('/changes'): return 'change'
        if path == '/tokens': return 'token'
        return 'plan'

    def carry_out(self, plan):
        for u in plan['upgrades']:
            d = u['deployment_id']
            cur = dict(self.m.deps[d]['run'])
            v = u['version']
            if self.rng.random() < .25:
                alts = spell_variants(u['ecosystem'], v, self.rng)
                if alts:
                    v = self.rng.choice(alts)
            cur[(u['ecosystem'], u['package'])] = v
            body = {'day': plan['day'], 'packages': [{'ecosystem': e, 'package': p, 'version': x} for (e, p), x in cur.items()]}
            self.do_post(('scanner',), '/deployments/%s/scans' % d, body, 'scan', pathid=d)

    def misc(self):
        m, r = self.m, self.rng
        c = r.randint(0, 7)
        if c == 7:
            bad = ['abc', '', '1.5', '-1', '+1', ' 1', '01', '1e2', '0x1', 'null', str(m.day + 1), str(m.day + 1000), '9' * 30]
            for ex in ('/exposures', '/summary'):
                v = r.choice(bad)
                st, j = self.get(ex, ('ops',), params={'as_of': v})
                if st != 422:
                    self.fail('%s as_of=%r' % (ex, v), 422, (st, j))
            d = r.choice(list(m.deps))
            st, j = self.get('/deployments/' + d, ('ops',), params={'as_of': r.choice(bad)})
            if st != 422:
                self.fail('deployment bad as_of', 422, (st, j))
            st, j = self.get('/deployments/nodepx', ('ops',), params={'as_of': 'abc'})
            self.same_err(self.err(404, 'not_found'), (st, j), 'unknown dep with bad as_of')
            st, j = self.get('/exposures', ('ops',), params={'limit': 0, 'as_of': 0})
            if st != 422:
                self.fail('limit=0 with as_of', 422, (st, j))
            self.same_err(self.err(403, 'forbidden'), self.get('/summary', ('team', r.choice(list(m.teams))), params={'as_of': 'abc'}), 'team summary bad as_of')
            r2 = self.http.get('/summary?as_of=0&as_of=0', headers={'Authorization': 'Bearer tops'})
            if r2.status_code != 422:
                self.fail('repeated as_of', 422, r2.status_code)
        elif c == 0:
            self.same_err(self.err(401, 'unauthenticated'), self.get('/summary', token='bogus'), 'bogus token')
        elif c == 1:
            t = r.choice(['feed', 'scanner'])
            self.same_err(self.err(403, 'forbidden'), self.get('/summary', (t,)), 'feed summary')
        elif c == 2:
            tm = r.choice(list(m.teams))
            self.same_err(self.err(403, 'forbidden'), self.get('/advisories/A1', ('team', tm)), 'team advisory')
        elif c == 3:
            d = r.choice(list(m.deps))
            other = [t for t in m.teams if t != m.deps[d]['team_id']]
            if other:
                self.same_err(self.err(404, 'not_found'), self.get('/exposures', ('team', other[0]), params={'deployment_id': d}), 'team other dep exposures')
        elif c == 4:
            for lim in ('0', '501', 'x', '1.5', '-1', ''):
                st, j = self.get('/exposures', ('ops',), params={'limit': lim})
                if st != 422:
                    self.fail('limit=%r' % lim, 422, (st, j))
            for af in ('nosep', 'a/b/c', '/b', 'a/', 'a b/c', 'x' * 65 + '/c'):
                st, j = self.get('/exposures', ('ops',), params={'after': af})
                if st != 422:
                    self.fail('after=%r' % af, 422, (st, j))
        elif c == 5:
            for e in ('', 'Heron', 'plain ', 'cran', 'PLAIN', 'null'):
                st, j = self.get('/exposures', ('ops',), params={'ecosystem': e})
                if st != 422:
                    self.fail('ecosystem=%r' % e, 422, (st, j))
            r2 = self.http.get('/exposures?ecosystem=plain&ecosystem=wren', headers={'Authorization': 'Bearer tops'})
            if r2.status_code != 422:
                self.fail('repeated ecosystem', 422, r2.status_code)
        else:
            st, j = self.get('/exposures', ('ops',), params={'deployment_id': 'nodep'})
            self.same_err(self.err(404, 'not_found'), (st, j), 'unknown deployment filter')

    def restart(self):
        subprocess.run(self.a.restart_cmd, shell=True, check=True, timeout=300)
        t0 = time.time()
        while time.time() - t0 < 60:
            try:
                if self.http.get('/health').status_code == 200:
                    return
            except Exception:
                pass
            time.sleep(.5)
        self.fail('restart: no health in 60s', 'healthy', None)

    def run(self):
        self.setup()
        for i in range(1, self.a.steps + 1):
            self.step()
            if i % self.a.check_every == 0:
                self.check_reads()
            if self.a.restart_cmd and i % self.a.restart_every == 0:
                self.restart()
                self.check_reads(full=True)
        self.check_reads(full=True)
        if os.environ.get('ORACLE_STATS'):
            for k in sorted(self.stat): print('  ', k, self.stat[k])
        print('OK seed=%d steps=%d requests=%d mix=%s exposures=%d day=%d plans=%d yanked=%d freezes=%d' % (
            self.a.seed, self.a.steps, self.nreq, self.mixes, len(self.m.exp), self.m.day, len(self.m.plans),
            len(self.m.yanked), sum(len(x['freezes']) for x in self.m.deps.values())))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--steps', type=int, default=2000)
    ap.add_argument('--teams', type=int, default=3)
    ap.add_argument('--deps', type=int, default=12)
    ap.add_argument('--pkgs', type=int, default=3)
    ap.add_argument('--check-every', type=int, default=25)
    ap.add_argument('--restart-cmd', default=None)
    ap.add_argument('--restart-every', type=int, default=700)
    Runner(ap.parse_args()).run()
