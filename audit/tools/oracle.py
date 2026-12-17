"""Auditor oracle for Exposure stage 1.

An independent model of the specification (written from the text only).  It
computes the expected status/body of every request itself, compares the service
and stops at the first difference.  Plans are checked against rules 3 and 4,
not against a fixed answer.

usage: python oracle.py --url http://127.0.0.1:18400 --seed 1 --steps 3000
         [--restart-cmd 'docker restart auditor-svc'] [--restart-every 700]
         [--teams 3 --deps 12 --pkgs 6 --check-every 25] [--tokens-form a]
"""
import os, argparse, json, random, re, subprocess, sys, time
import httpx

VER = re.compile(r'(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})', re.ASCII)
PKG = re.compile(r'[a-z0-9][a-z0-9-]{0,63}', re.ASCII)
IDP = re.compile(r'[A-Za-z0-9_.:-]{1,64}', re.ASCII)


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def vtuple(s):
    return tuple(int(c) for c in s.split('.'))


def valid_ver(s):
    return isinstance(s, str) and VER.fullmatch(s) is not None


def valid_pkg(s):
    return isinstance(s, str) and PKG.fullmatch(s) is not None


def valid_id(s):
    return isinstance(s, str) and IDP.fullmatch(s) is not None


def valid_day(d):
    return is_int(d) and d >= 0


def in_range(v, r):
    t = vtuple(v)
    if r['introduced'] is not None and t < vtuple(r['introduced']):
        return False
    if r['fixed'] is not None and not t < vtuple(r['fixed']):
        return False
    return True


def in_any(v, ranges):
    return any(in_range(v, r) for r in ranges)


def sla(sev):
    return 7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180


def keys_exact(d, keys):
    return isinstance(d, dict) and set(d) == set(keys)


class Mismatch(Exception):
    pass


class Model:
    def __init__(self, reset):
        self.reset(reset)

    def reset(self, body):
        self.teams = {t['team_id']: t['token'] for t in body['teams']}
        self.tok = {}  # token -> caller tuple
        for t in body['teams']:
            self.tok[t['token']] = ('team', t['team_id'])
        self.tok[body['feed_token']] = ('feed',)
        self.tok[body['scanner_token']] = ('scanner',)
        self.tok[body['ops_token']] = ('ops',)
        self.held = set(self.tok)
        self.deps = {}
        for d in body['deployments']:
            self.deps[d['deployment_id']] = dict(team_id=d['team_id'], criticality=d['criticality'],
                                                 windows=list(d['windows']), run={}, last_scan=None)
        self.rel = {}  # pkg -> set(version)
        self.adv = {}
        self.exp = {}  # (dep, adv) -> dict(opened_day, fix_by)
        self.plans = {}  # day -> response
        self.day = 0
        self.idem = {}  # (caller, key) -> (path, body_json_canon, status, resp)
        self.accepted = []

    # ---------- derived ----------
    def exposure_view(self, k):
        d, a = k
        e = self.exp[k]
        adv = self.adv[a]
        return {"deployment_id": d, "advisory_id": a, "package": adv['package'],
                "version": self.deps[d]['run'][adv['package']], "opened_day": e['opened_day'],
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
                "packages": [{"package": p, "version": x['run'][p]} for p in sorted(x['run'])],
                "last_scan_day": x['last_scan']}

    def adv_view(self, a):
        x = self.adv[a]
        return {"advisory_id": a, "package": x['package'], "ranges": x['ranges'], "severity": x['severity'],
                "likelihood": x['likelihood'], "published_day": x['published_day'],
                "exploited_day": x['exploited_day']}

    def holds(self, d, a):
        adv = self.adv[a]
        v = self.deps[d]['run'].get(adv['package'])
        return v is not None and in_any(v, adv['ranges'])

    def refresh_dep(self, d, day):
        for a in self.adv:
            h = self.holds(d, a)
            k = (d, a)
            if h and k not in self.exp:
                self.exp[k] = dict(opened_day=day, fix_by=day + sla(self.adv[a]['severity']))
            elif not h and k in self.exp:
                del self.exp[k]

    def exposures_sorted(self, team=None, dep=None):
        ks = sorted(self.exp)
        if team is not None:
            ks = [k for k in ks if self.deps[k[0]]['team_id'] == team]
        if dep is not None:
            ks = [k for k in ks if k[0] == dep]
        return ks

    # ---------- plan rules ----------
    def check_plan(self, day, slots, ups):
        errs = []
        seen = set()
        for u in ups:
            if not keys_exact(u, ['deployment_id', 'package', 'version']):
                return ['bad upgrade shape %r' % (u,)]
            d, p, v = u['deployment_id'], u['package'], u['version']
            if d not in self.deps:
                errs.append('unknown deployment %s' % d); continue
            if (d, p) in seen:
                errs.append('two upgrades for %s/%s' % (d, p))
            seen.add((d, p))
            if day % 7 not in self.deps[d]['windows']:
                errs.append('%s not in window on day %d' % (d, day))
            run = self.deps[d]['run'].get(p)
            if run is None:
                errs.append('%s does not run %s' % (d, p)); continue
            if not valid_ver(v) or v not in self.rel.get(p, ()):
                errs.append('%s %s not released' % (p, v)); continue
            if not vtuple(v) > vtuple(run):
                errs.append('%s %s not newer than %s' % (p, v, run))
        if len(ups) > slots:
            errs.append('%d upgrades > slots %d' % (len(ups), slots))
        if len(ups) < slots and not os.environ.get('ORACLE_FAST'):
            for d, x in self.deps.items():
                if day % 7 not in x['windows']:
                    continue
                for p, run in x['run'].items():
                    if (d, p) in seen:
                        continue
                    exps = [self.adv[a]['ranges'] for (dd, a) in self.exp if dd == d and self.adv[a]['package'] == p]
                    for v in self.rel.get(p, ()):
                        if vtuple(v) > vtuple(run) and any(not in_any(v, r) for r in exps):
                            errs.append('plan has %d<%d upgrades but %s/%s -> %s would close an exposure'
                                        % (len(ups), slots, d, p, v))
                            break
                    else:
                        continue
                    break
                else:
                    continue
                break
        return errs


# ---------- request validation (body only) ----------

def v_release(b):
    return keys_exact(b, ['package', 'version', 'day']) and valid_pkg(b['package']) and valid_ver(b['version']) and valid_day(b['day'])


def v_range(r):
    if not keys_exact(r, ['introduced', 'fixed']):
        return False
    for k in r:
        if r[k] is not None and not valid_ver(r[k]):
            return False
    if r['introduced'] is not None and r['fixed'] is not None and not vtuple(r['introduced']) < vtuple(r['fixed']):
        return False
    return True


def v_adv(b):
    return (keys_exact(b, ['advisory_id', 'package', 'ranges', 'severity', 'likelihood', 'day'])
            and valid_id(b['advisory_id']) and valid_pkg(b['package'])
            and isinstance(b['ranges'], list) and 1 <= len(b['ranges']) <= 10 and all(v_range(r) for r in b['ranges'])
            and is_int(b['severity']) and 0 <= b['severity'] <= 100
            and is_int(b['likelihood']) and 0 <= b['likelihood'] <= 1000 and valid_day(b['day']))


def v_exploited(b):
    return keys_exact(b, ['day']) and valid_day(b['day'])


def v_scan(b):
    if not (keys_exact(b, ['day', 'packages']) and valid_day(b['day']) and isinstance(b['packages'], list)):
        return False
    names = []
    for p in b['packages']:
        if not (keys_exact(p, ['package', 'version']) and valid_pkg(p['package']) and valid_ver(p['version'])):
            return False
        names.append(p['package'])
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


def v_token(b, form):
    # R1: besides token and day exactly one designator: team_id | feed:true | scanner:true | role:"feed"/"scanner"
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


class Runner:
    def __init__(self, a):
        self.a = a
        self.rng = random.Random(a.seed)
        self.http = httpx.Client(base_url=a.url, timeout=10)
        self.n = 0
        self.log = []
        self.nreq = 0
        self.mixes = {}

    # ----- raw call -----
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
        return r.status_code, j

    def fail(self, what, exp, got):
        print('MISMATCH', what)
        print('  expected', json.dumps(exp)[:600])
        print('  got     ', json.dumps(got)[:600])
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
        self.pkgs = ['p%d' % i for i in range(a.pkgs)] + ['lib-z']
        self.vers = ['0.0.0', '0.9.0', '1.0.0', '1.2.0', '1.9.0', '1.10.0', '2.0.0', '10.0.0']
        self.keyn = 0
        self.keys_used = []

    def token_of(self, caller):
        for t, c in self.m.tok.items():
            if c == caller:
                return t
        return None

    # ----- generic expected pipeline -----
    def do_post(self, caller_name, path, body, ep, key=None, token_override=None, pathid=None):
        """caller_name: tuple caller or None.  ep: endpoint kind.  Returns after compare+apply."""
        m = self.m
        key = key if key is not None else self.fresh_key()
        token = token_override if token_override is not None else (self.token_of(caller_name) if caller_name else None)
        allowed = {'release': ('feed',), 'advisory': ('feed',), 'exploited': ('feed',), 'scan': ('scanner',),
                   'change': ('ops',), 'token': ('ops',), 'plan': ('ops',)}[ep]
        got = self.call('POST', path, token, body, key)
        caller = m.tok.get(token) if token is not None else None
        # 1 token
        if caller is None:
            return self.same_err(self.err(401, 'unauthenticated'), got, 'unauth ' + path)
        if caller[0] not in allowed:
            return self.same_err(self.err(403, 'forbidden'), got, 'forbidden ' + path)
        # 3 path ids
        if ep == 'scan' or ep == 'change':
            if pathid not in m.deps:
                return self.same_err(self.err(404, 'not_found'), got, 'path dep')
        if ep == 'exploited' and pathid not in m.adv:
            return self.same_err(self.err(404, 'not_found'), got, 'path adv')
        # 4 body + key
        keyok = isinstance(key, str) and 1 <= len(key) <= 200
        valid = {'release': v_release, 'advisory': v_adv, 'exploited': v_exploited, 'scan': v_scan,
                 'change': v_change, 'plan': v_plan, 'token': lambda b: v_token(b, self.a.tokens_form)}[ep](body)
        if not keyok or not valid:
            return self.same_err(self.err(422, 'validation_failed'), got, 'validation %s %s' % (path, json.dumps(body)[:200]))
        # 5 repeated key
        ck = (caller, key)
        canon = json.dumps(body, sort_keys=True)
        if ck in m.idem:
            p0, c0, st0, r0 = m.idem[ck]
            if p0 == path and c0 == canon:
                if got != (st0, r0):
                    self.fail('replay %s' % path, (st0, r0), got)
                return got
            return self.same_err(self.err(409, 'idempotency_key_reuse'), got, 'key reuse')
        # 6 stale
        def refuse(code, st=409):
            e = self.err(st, code)
            m.idem[ck] = (path, canon, e[0], got[1])
            self.same_err(e, got, '%s %s' % (code, path))
            m.idem[ck] = (path, canon, got[0], got[1])
            return got
        day = body['day']
        if day < m.day:
            return refuse('stale_time')
        # 7 state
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
            if b['version'] in m.rel.get(b['package'], ()):
                return refuse('already_released')
            m.rel.setdefault(b['package'], set()).add(b['version'])
            self.done(ck, path, canon, got, 201, {'release': {'package': b['package'], 'version': b['version'], 'day': day}}, day)
        elif ep == 'advisory':
            if b['advisory_id'] in m.adv:
                return refuse('already_exists')
            a = b['advisory_id']
            m.adv[a] = dict(package=b['package'], ranges=b['ranges'], severity=b['severity'], likelihood=b['likelihood'],
                            published_day=day, exploited_day=None)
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
                if p['version'] not in m.rel.get(p['package'], ()):
                    return refuse('unknown_release')
            x = m.deps[pathid]
            x['run'] = {p['package']: p['version'] for p in b['packages']}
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
        # exposures: ops, paged with random limit, plus team and dep filter
        self.check_exposures(None, None)
        t = self.rng.choice(list(m.teams))
        self.check_exposures(t, None)
        d = self.rng.choice(list(m.deps))
        self.check_exposures(m.deps[d]['team_id'] if self.rng.random() < .5 else None, d)

    def check_exposures(self, team, dep):
        m = self.m
        exp_all = m.exposures_sorted(team, dep)
        caller = ('team', team) if team else ('ops',)
        limit = self.rng.choice([1, 2, 3, 5, 7, 100, 500]) if len(exp_all) < 300 else self.rng.choice([97, 100, 333, 500])
        after = None
        out = []
        for _ in range(100000):
            params = {'limit': limit}
            if dep:
                params['deployment_id'] = dep
            if after:
                params['after'] = after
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
                    self.fail('exposure list team=%s dep=%s at %d (limit %d)' % (team, dep, i, limit), y, x)
        # default limit
        if not dep and not team:
            st, j = self.get('/exposures', ('ops',))
            e100 = exp[:100]
            if st != 200 or j['exposures'] != e100 or j['has_more'] != (len(exp) > 100):
                self.fail('default limit', (len(e100), len(exp) > 100), (st, len(j.get('exposures', []))))

    # ----- generators -----
    def day_next(self):
        m = self.m
        r = self.rng.random()
        if r < .55:
            return m.day
        if r < .93:
            return m.day + self.rng.randint(1, 3)
        return m.day + self.rng.randint(4, 40)

    def rand_range(self):
        v = self.vers
        i = self.rng.random()
        if i < .15:
            return {'introduced': None, 'fixed': self.rng.choice(v)}
        if i < .3:
            return {'introduced': self.rng.choice(v), 'fixed': None}
        if i < .35:
            return {'introduced': None, 'fixed': None}
        a, b = sorted(self.rng.sample(v, 2), key=vtuple)
        return {'introduced': a, 'fixed': b}

    def mutate(self, body):
        """Sometimes break a valid body in a way the validator decides."""
        r = self.rng
        if not isinstance(body, dict) or r.random() > .12:
            return body
        b = json.loads(json.dumps(body))
        k = r.choice(list(b))
        c = r.randint(0, 6)
        if c == 0:
            del b[k]
        elif c == 1:
            b['extra'] = 1
        elif c == 2:
            b[k] = None
        elif c == 3:
            b[k] = '1.0'
        elif c == 4:
            b[k] = -1 if (k == 'day' or r.random() < .5) else 1000000
        elif c == 5:
            b[k] = 75.0 if r.random() < .5 else True
        else:
            b[k] = [] if r.random() < .5 else {}
        return b

    def step(self):
        m, r = self.m, self.rng
        kind = r.choices(['release', 'advisory', 'exploited', 'scan', 'change', 'plan', 'token', 'replay', 'misc'],
                         [14, 12, 5, 26, 7, 8, 3, 8, 3])[0]
        day = self.day_next()
        self.mixes[kind] = self.mixes.get(kind, 0) + 1
        if kind == 'release':
            body = {'package': r.choice(self.pkgs), 'version': r.choice(self.vers), 'day': day}
            self.do_post(('feed',), '/releases', self.mutate(body), 'release')
        elif kind == 'advisory':
            n = r.choice([1, 1, 1, 2, 3, 10])
            body = {'advisory_id': r.choice(['A%d' % r.randint(1, 40), 'a%d' % r.randint(1, 5), 'CVE-%d' % r.randint(1, 9)]),
                    'package': r.choice(self.pkgs), 'ranges': [self.rand_range() for _ in range(n)],
                    'severity': r.choice([0, 39, 40, 69, 70, 89, 90, 100, r.randint(0, 100)]),
                    'likelihood': r.randint(0, 1000), 'day': day}
            self.do_post(('feed',), '/advisories', self.mutate(body), 'advisory')
        elif kind == 'exploited':
            a = r.choice(list(m.adv) + ['nope']) if m.adv else 'nope'
            self.do_post(('feed',), '/advisories/%s/exploited' % a, self.mutate({'day': day}), 'exploited', pathid=a)
        elif kind == 'scan':
            d = r.choice(list(m.deps) + (['nodep'] if r.random() < .02 else []))
            avail = [(p, v) for p in self.pkgs for v in m.rel.get(p, ())]
            if r.random() < .08:
                avail.append((r.choice(self.pkgs), r.choice(self.vers)))
            r.shuffle(avail)
            cur = m.deps.get(d, {'run': {}})['run']
            pk = []
            seen = set()
            if r.random() < .5:  # mostly keep the current set, change a bit
                for p, v in cur.items():
                    if r.random() < .8:
                        pk.append((p, v)); seen.add(p)
            for p, v in avail[:r.randint(0, 5)]:
                if p not in seen:
                    pk.append((p, v)); seen.add(p)
            r.shuffle(pk)
            body = {'day': day, 'packages': [{'package': p, 'version': v} for p, v in pk]}
            if r.random() < .03 and pk:
                body['packages'].append(dict(body['packages'][0]))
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
            body = {'day': day, 'slots': r.choice([0, 1, 2, 3, 5, 10, 50, 1000])}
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
            else:  # key reuse on other path of the same caller
                other = '/plans' if ep != 'plan' else '/releases'
                oep = self.ep_of(other)
                self.do_post(caller, other, {'day': m.day, 'slots': 1} if oep == 'plan' else {'package': 'p0', 'version': '1.0.0', 'day': m.day}, oep, key=key)
        else:
            self.misc()

    def ep_of(self, path):
        if path == '/releases': return 'release'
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
            cur[u['package']] = u['version']
            body = {'day': plan['day'], 'packages': [{'package': p, 'version': v} for p, v in cur.items()]}
            self.do_post(('scanner',), '/deployments/%s/scans' % d, body, 'scan', pathid=d)

    def misc(self):
        m, r = self.m, self.rng
        c = r.randint(0, 5)
        if c == 0:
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
        print('OK seed=%d steps=%d requests=%d mix=%s exposures=%d day=%d plans=%d' % (
            self.a.seed, self.a.steps, self.nreq, self.mixes, len(self.m.exp), self.m.day, len(self.m.plans)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--steps', type=int, default=2000)
    ap.add_argument('--teams', type=int, default=3)
    ap.add_argument('--deps', type=int, default=12)
    ap.add_argument('--pkgs', type=int, default=6)
    ap.add_argument('--check-every', type=int, default=25)
    ap.add_argument('--restart-cmd', default=None)
    ap.add_argument('--restart-every', type=int, default=700)
    ap.add_argument('--tokens-form', default='a')
    Runner(ap.parse_args()).run()
