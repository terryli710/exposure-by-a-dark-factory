"""Dense small-case check of rules 3 (requirements) and 4 (sets) for stage 3.
Each trial: reset, a few packages with dense requirements, 1-3 deployments, advisories, a plan.
The plan is checked exactly (oracle3.Model.check_plan: brute force over sets).
usage: r34.py URL SEED TRIALS [eco]"""
import sys, os, random, json, httpx
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle3 as O
url, seed, trials = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
eco = sys.argv[4] if len(sys.argv) > 4 else 'plain'
rng = random.Random(seed)
H = {'plain': ['1.0.0', '1.1.0', '1.2.0', '2.0.0', '2.1.0'], 'wren': ['1.0.0', '1.1.0', '1.2.0', '2.0.0', '2.1.0'],
     'heron': ['1', '1.1', '1.2', '2', '2.1'], 'crane': ['1', '1.1', '1.2', '2', '2.1']}[eco]
cl = httpx.Client(base_url=url, timeout=20)
n = 0; stats = dict(plans=0, upgrades=0, withreq=0, spare=0, multi=0)
def P(path, body, tok, key):
    r = cl.post(path, json=body, headers={'Authorization': 'Bearer ' + tok, 'Idempotency-Key': key})
    return r
for t in range(trials):
    names = rng.sample(['a', 'b', 'c', 'd', 'e'], rng.randint(2, 4))
    nd = rng.randint(1, 3)
    deps = [{'deployment_id': 'd%d' % i, 'team_id': 't1', 'criticality': rng.randint(1, 5), 'windows': [0, 1, 2, 3, 4, 5, 6] if rng.random() < .85 else [1]} for i in range(nd)]
    rb = {'teams': [{'team_id': 't1', 'token': 'tt1'}], 'deployments': deps, 'feed_token': 'tf', 'scanner_token': 'ts', 'ops_token': 'to'}
    assert cl.post('/_test/reset', json=rb).status_code == 204
    m = O.Model(rb)
    k = 0
    def key():
        global k
        k += 1
        return 'k%d' % k
    def ecobody(b):
        if eco != 'plain' or rng.random() < .5:
            b['ecosystem'] = eco
        return b
    def rg():
        i = rng.random()
        if i < .2: return {'introduced': None, 'fixed': rng.choice(H[1:])}
        if i < .4: return {'introduced': rng.choice(H[:-1]), 'fixed': None}
        a, b = sorted(rng.sample(range(len(H)), 2))
        return {'introduced': H[a], 'fixed': H[b]}
    for nm in names:
        for v in H:
            req = []
            if rng.random() < .55:
                pool = [x for x in names if x != nm] + (['zz'] if rng.random() < .1 else [])
                for q in rng.sample(pool, rng.randint(1, min(3, len(pool)))):
                    req.append({'package': q, 'range': rg()})
            body = ecobody({'package': nm, 'version': v, 'day': 0, 'requires': req})
            r = P('/releases', body, 'tf', key())
            assert r.status_code == 201, (r.status_code, r.text, body)
            m.apply_state('release', body, None)
    for i in range(rng.randint(1, 3)):
        nm = rng.choice(names)
        body = ecobody({'advisory_id': 'A%d' % i, 'package': nm, 'ranges': [rg() for _ in range(rng.choice([1, 1, 2]))], 'severity': rng.randint(0, 100), 'likelihood': 5, 'day': 0})
        r = P('/advisories', body, 'tf', key())
        assert r.status_code == 201, r.text
        m.apply_state('advisory', body, None)
    for d in deps:
        pk = rng.sample(names, rng.randint(1, len(names)))
        body = {'day': 1, 'packages': [ecobody({'package': p, 'version': rng.choice(H[:3])}) for p in pk]}
        r = P('/deployments/%s/scans' % d['deployment_id'], body, 'ts', key())
        assert r.status_code == 200, r.text
        m.apply_state('scan', body, d['deployment_id'])
    day = 2
    if rng.random() < .3:  # yank a version
        nm = rng.choice(names); v = rng.choice(H[1:])
        body = ecobody({'package': nm, 'version': v, 'day': 1})
        r = P('/yanks', body, 'tf', key())
        if r.status_code == 200:
            m.yanked.add((eco, nm, m.canon(eco, v)))
    if rng.random() < .25 and deps:
        body = {'deployment_id': 'd0', 'from': 2, 'until': 4, 'day': 1}
        r = cl.post('/freezes', json=body, headers={'Authorization': 'Bearer to', 'Idempotency-Key': key()})
        assert r.status_code == 201
        m.deps['d0']['freezes'].append((2, 4))
    m.day = 1
    slots = rng.randint(0, 6)
    r = P('/plans', {'day': day, 'slots': slots}, 'to', key())
    assert r.status_code == 201, r.text
    pl = r.json()['plan']
    errs = m.check_plan(day, slots, pl['upgrades'])
    stats['plans'] += 1; stats['upgrades'] += len(pl['upgrades'])
    stats['withreq'] += any(m.reqs_of((u['ecosystem'], u['package']), u['version']) for u in pl['upgrades'])
    if errs:
        print('VIOLATION trial', t, errs)
        print(json.dumps(pl))
        for d in deps: print(d, {k: v for k, v in m.deps[d['deployment_id']]['run'].items()})
        print('releases', {k: {c: (v, m.relreq[(k[0], k[1], c)]) for c, v in vs.items()} for k, vs in m.rel.items()} if False else '')
        print('exp', list(m.exp)); print('adv', m.adv); print('yanked', m.yanked, 'freezes', m.deps['d0']['freezes'])
        sys.exit(1)
print('OK', eco, 'seed', seed, stats)
