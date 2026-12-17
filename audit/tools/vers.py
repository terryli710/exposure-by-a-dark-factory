"""Auditor's own version grammars and orders for the four ecosystems (stage 2).

Written from the specification text only.  parse(eco, text) -> canonical key or
None (not a version of that ecosystem).  cmp(eco, a, b) -> -1/0/1 on parsed keys.
Two texts are "the same version" when cmp == 0; canon(eco, text) is then equal.

Self test:  python vers.py   (cross-checks crane against a second, loop-style
implementation and checks that every order is a total preorder on random data).
"""
import random
import re
import sys
from functools import cmp_to_key

ECOS = ('plain', 'wren', 'heron', 'crane')
NUM = r'(?:0|[1-9][0-9]{0,8})'
ID = r'[0-9A-Za-z-]+'

R_PLAIN = re.compile(r'(%s)\.(%s)\.(%s)' % (NUM, NUM, NUM), re.ASCII)
R_WREN = re.compile(r'(%s)\.(%s)\.(%s)(?:-(%s(?:\.%s)*))?(?:\+(%s(?:\.%s)*))?' % (NUM, NUM, NUM, ID, ID, ID, ID), re.ASCII)
R_HERON = re.compile(r'(?:(%s)!)?(%s(?:\.%s){0,4})(?:(a|b|rc)(%s)|\.(post|dev)(%s))?' % (NUM, NUM, NUM, NUM, NUM), re.ASCII)
R_CRANE = re.compile(r'(?:(%s):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?' % NUM, re.ASCII)
R_NUMID = re.compile(r'[0-9]+', re.ASCII)
R_NUM = re.compile(NUM, re.ASCII)


def _ok_runs(s):
    return all(len(m) <= 9 for m in re.findall(r'[0-9]+', s))


# ---- plain ----
def parse_plain(s):
    m = R_PLAIN.fullmatch(s)
    return tuple(int(x) for x in m.groups()) if m else None


# ---- wren ----
def parse_wren(s):
    m = R_WREN.fullmatch(s)
    if not m:
        return None
    maj, mi, pa, pre, build = m.groups()
    if pre is None:
        pk = (1,)
    else:
        ids = []
        for i in pre.split('.'):
            if R_NUMID.fullmatch(i):
                if not R_NUM.fullmatch(i):
                    return None
                ids.append((1, int(i), ''))
            else:
                ids.append((0, 0, i))
        pk = (0, tuple(ids))
    return (int(maj), int(mi), int(pa), pk)


# ---- heron ----
SUF = {'.dev': 0, 'a': 1, 'b': 2, 'rc': 3, '': 4, '.post': 5}


def parse_heron(s):
    m = R_HERON.fullmatch(s)
    if not m:
        return None
    ep, rel, k1, n1, k2, n2 = m.groups()
    comps = [int(x) for x in rel.split('.')]
    while len(comps) < 5:
        comps.append(0)
    if k1:
        suf = (SUF[k1], int(n1))
    elif k2:
        suf = (SUF['.' + k2], int(n2))
    else:
        suf = (SUF[''], 0)
    return (int(ep or 0), tuple(comps), suf)


# ---- crane ----
END = 1


def _w(c):
    if c == '~':
        return 0
    if c == '.':
        return 2000
    if c == '+':
        return 3000
    return 1000 + ord(c)  # letters, by code point


def _part(s):
    """list of (nondigit weights + END, digits value) pairs, trailing neutral pairs stripped."""
    runs = []
    i = 0
    n = len(s)
    while i < n:
        j = i
        while j < n and not s[j].isdigit():
            j += 1
        k = j
        while k < n and s[k].isdigit():
            k += 1
        runs.append((tuple(_w(c) for c in s[i:j]) + (END,), int(s[j:k]) if k > j else 0))
        i = k
    while runs and runs[-1] == ((END,), 0):
        runs.pop()
    return tuple(runs)


def parse_crane(s):
    m = R_CRANE.fullmatch(s)
    if not m:
        return None
    ep, up, rev = m.groups()
    if not _ok_runs(up) or (rev is not None and not _ok_runs(rev)):
        return None
    return (int(ep or 0), _part(up), _part(rev if rev is not None else '0'))


def _cmp_runs(a, b):
    n = max(len(a), len(b))
    pad = ((END,), 0)
    for i in range(n):
        x = a[i] if i < len(a) else pad
        y = b[i] if i < len(b) else pad
        if x != y:
            return -1 if x < y else 1
    return 0


def parse(eco, s):
    if not isinstance(s, str) or len(s) > 64:
        return None
    return {'plain': parse_plain, 'wren': parse_wren, 'heron': parse_heron, 'crane': parse_crane}[eco](s)


def cmp(eco, a, b):
    if eco == 'crane':
        if a[0] != b[0]:
            return -1 if a[0] < b[0] else 1
        c = _cmp_runs(a[1], b[1])
        return c if c else _cmp_runs(a[2], b[2])
    return (a > b) - (a < b)


def canon(eco, k):
    """hashable key equal for the same version"""
    if eco == 'wren':
        return k
    return k


def same(eco, a, b):
    return cmp(eco, a, b) == 0


def cmpt(eco, s, t):
    return cmp(eco, parse(eco, s), parse(eco, t))


# ---- second implementation of crane (loop style), for the self test only ----
def crane_loop_cmp_part(a, b):
    i = j = 0
    while i < len(a) or j < len(b):
        # non-digit run
        while (i < len(a) and not a[i].isdigit()) or (j < len(b) and not b[j].isdigit()):
            ca = _w(a[i]) if i < len(a) and not a[i].isdigit() else END
            cb = _w(b[j]) if j < len(b) and not b[j].isdigit() else END
            if ca != cb:
                return -1 if ca < cb else 1
            if ca == END:  # both ended (equal END)
                break
            i += 1
            j += 1
        si = i
        while i < len(a) and a[i].isdigit():
            i += 1
        sj = j
        while j < len(b) and b[j].isdigit():
            j += 1
        na = int(a[si:i]) if i > si else 0
        nb = int(b[sj:j]) if j > sj else 0
        if na != nb:
            return -1 if na < nb else 1
    return 0


def crane_loop_cmp(s, t):
    ma, mb = R_CRANE.fullmatch(s), R_CRANE.fullmatch(t)
    ea, ua, ra = ma.groups()
    eb, ub, rb = mb.groups()
    ea, eb = int(ea or 0), int(eb or 0)
    if ea != eb:
        return -1 if ea < eb else 1
    c = crane_loop_cmp_part(ua, ub)
    if c:
        return c
    return crane_loop_cmp_part(ra if ra is not None else '0', rb if rb is not None else '0')


# ---- random version texts (valid ones, with equal-by-order spellings) ----
def rnd(eco, r):
    num = lambda: r.choice([0, 0, 1, 2, 3, 9, 10, 11, 99, 100, 12345, 999999999])
    if eco == 'plain':
        return '%d.%d.%d' % (num(), num(), num())
    if eco == 'wren':
        s = '%d.%d.%d' % (r.choice([0, 1, 2]), r.choice([0, 1, 10]), r.choice([0, 1, 9]))
        if r.random() < .6:
            ids = []
            for _ in range(r.randint(1, 3)):
                ids.append(r.choice(['rc', 'alpha', 'Alpha', 'a-b', '-', 'x1', '1', '2', '10', '0', '999999999', 'beta', 'RC']))
            s += '-' + '.'.join(ids)
        if r.random() < .3:
            s += '+' + '.'.join(r.choice(['a', 'b', '001', '0', 'x-y']) for _ in range(r.randint(1, 2)))
        return s
    if eco == 'heron':
        s = ''
        if r.random() < .3:
            s = '%d!' % r.choice([0, 1, 2])
        s += '.'.join(str(r.choice([0, 0, 1, 2, 10])) for _ in range(r.randint(1, 5)))
        t = r.random()
        if t < .5:
            s += r.choice(['a', 'b', 'rc']) + str(r.choice([0, 1, 2, 10]))
        elif t < .7:
            s += r.choice(['.post', '.dev']) + str(r.choice([0, 1, 2, 10]))
        return s
    s = ''
    if r.random() < .3:
        s = '%d:' % r.choice([0, 1, 2])
    s += str(r.choice([0, 1, 2, 10, 9, '02', '1']))
    for _ in range(r.randint(0, 4)):
        s += r.choice(['.', '+', '~', 'a', 'b', 'B', 'rc', '0', '1', '2', '02', '10', 'dfsg'])
    if r.random() < .4:
        s += '-' + ''.join(r.choice(['.', '+', '~', 'a', 'z', '0', '1', '2', '10']) for _ in range(r.randint(1, 4)))
    return s


def selftest(n=20000, seed=1):
    r = random.Random(seed)
    bad = 0
    for _ in range(n):
        s, t = rnd('crane', r), rnd('crane', r)
        ps, pt = parse('crane', s), parse('crane', t)
        if ps is None or pt is None:
            continue  # the generator may glue digit runs past 9 digits; those are invalid by design
        a, b = cmp('crane', ps, pt), crane_loop_cmp(s, t)
        if a != b:
            print('crane disagree', s, t, a, b)
            bad += 1
    for eco in ECOS:
        xs = []
        for _ in range(300):
            s = rnd(eco, r)
            p = parse(eco, s)
            if p is None:
                if eco != 'crane':
                    print('generator made an invalid', eco, s)
                    bad += 1
                continue
            xs.append((s, p))
        ordered = sorted(xs, key=cmp_to_key(lambda x, y: cmp(eco, x[1], y[1])))
        for i in range(len(ordered) - 1):
            if cmp(eco, ordered[i][1], ordered[i + 1][1]) > 0:
                print('not sorted', eco)
                bad += 1
        # transitivity sample
        for _ in range(3000):
            x, y, z = (r.choice(xs)[1] for _ in range(3))
            if cmp(eco, x, y) <= 0 and cmp(eco, y, z) <= 0 and cmp(eco, x, z) > 0:
                print('intransitive', eco, x, y, z)
                bad += 1
            if cmp(eco, x, y) != -cmp(eco, y, x):
                print('asymmetric', eco)
                bad += 1
    print('selftest', 'FAILED %d' % bad if bad else 'ok')
    return bad


# fixed expectations from the specification text (a < b), checked by the self test
LESS = {
    'plain': [('1.9.0', '1.10.0'), ('0.0.0', '0.0.1')],
    'wren': [('1.0.0-zzz', '1.0.0'), ('1.0.0-a', '1.0.0-1'), ('1.0.0-rc.2', '1.0.0-rc.10'),
             ('1.0.0-rc', '1.0.0-rc.1'), ('1.0.0-1', '1.0.0-1.0'), ('1.0.0-RC', '1.0.0-rc'),
             ('1.0.0-1', '1.0.0-2'), ('1.0.0-9', '1.0.0-10'), ('1.0.0-a', '1.0.0-b'), ('1.0.0-a', '1.0.0-a-')],
    'heron': [('1.9', '1.10'), ('9.9', '1!0.1'), ('3.1.dev0', '3.1a0'), ('3.1a0', '3.1b0'), ('3.1b0', '3.1rc0'),
              ('3.1rc0', '3.1'), ('3.1', '3.1.post0'), ('2.0rc2', '2.0rc10'), ('2.0rc1', '2.0.0'),
              ('0!9.9.post9', '1!1.0.dev0'), ('2.0', '2.0.0.0.1')],
    'crane': [('1.0~rc1', '1.0'), ('1.0~~', '1.0~'), ('1.0~', '1.0'), ('1.0', '1.0a'), ('1.0a', '1.0.'),
              ('1.0.', '1.0+'), ('1.9', '1.10'), ('1.0-2', '1.0-10'), ('1.0-9', '1.1-1'), ('1.2', '1:0.1'),
              ('1.0B', '1.0a'), ('1.0a', '1.0b')],
}
SAME = {
    'wren': [('1.0.0+a', '1.0.0+b'), ('1.0.0-rc.1+x', '1.0.0-rc.1')],
    'heron': [('2.0', '2.0.0'), ('2.0', '0!2.0.0.0.0'), ('2.0rc1', '2.0.0rc1'), ('1', '1.0')],
    'crane': [('1.2', '1.2-0'), ('1.2', '0:1.2'), ('1.2', '1.02'), ('1.0a', '1.0a0'), ('1.2', '1.2-00')],
}


def fixed_checks():
    bad = 0
    for eco, prs in LESS.items():
        for a, b in prs:
            pa, pb = parse(eco, a), parse(eco, b)
            if pa is None or pb is None or cmp(eco, pa, pb) != -1 or cmp(eco, pb, pa) != 1:
                print('LESS failed', eco, a, b)
                bad += 1
    for eco, prs in SAME.items():
        for a, b in prs:
            pa, pb = parse(eco, a), parse(eco, b)
            if pa is None or pb is None or cmp(eco, pa, pb) != 0:
                print('SAME failed', eco, a, b)
                bad += 1
    return bad


VALID = {
    'plain': ['0.0.0', '1.10.0', '999999999.0.0'],
    'wren': ['1.4.0', '1.4.0-rc.2', '1.4.0+exp.7', '1.4.0-rc.2+exp.7', '1.0.0-a-b', '1.0.0--', '1.0.0+001', '1.0.0-RC.1',
             '1.0.0-0', '1.0.0-999999999', '1.0.0+1234567890123', '1.0.0-a.1.-'],
    'heron': ['2.0', '1.4.2', '1!0.3', '0!1', '2.0rc1', '2.0a1', '2.0b0', '2.0.post3', '3.1.dev0', '1.2.3.4.5', '1',
              '1.2.3.4.5.post0', '999999999!1'],
    'crane': ['1.2', '1.2-3', '2:0.9~rc1-1', '1.10+dfsg.1', '1.2-abc', '0:1', '1.0~', '1.0-~', '1.02', '1.2-.', '1.2-+',
              '1.a', '1+', '0:0-0', '999999999'],
}
INVALID = {
    'plain': ['1.0', '1.0.0-rc.1', '01.0.0', '1.0.0.0', '', ' 1.0.0', '1.0.0 ', '1.0.0\n', 'v1.0.0', '1.0.0000000000', '1234567890.0.0', '-1.0.0', '+1.0.0', '１.0.0'],
    'wren': ['1.4', '1.4.0.0', '01.4.0', '1.4.0-', '1.4.0+', '1.4.0-rc..2', '1.4.0-rc.', '1.4.0-.rc', '1.4.0-rc_2', '1.4.0 ', 'v1.4.0',
             '1.4.0-01', '1.4.0-1234567890', '1.4.0+a..b', '1.4.0+a+b', '1.4.0-é', '1.4.0\n', '1.4.0-rc.1-+', '1.4.0+.a'],
    'heron': ['1.2.3.4.5.6', '!1', 'x!1', '01.0', '1.00', '0!01', '2.0rc01', '2.0rc', '2.0.post', '2.0rc1.post1', '2.0a1.dev0', '2.0RC1',
              '2.0.POST3', '2.0.0.', '2..0', 'v2.0', '2.0-1', '2.0+local', '2.0.rc1', '2.0post3', '', '2.0dev1', '2.0.a1', '1!2!3', '1.2c1', '2.0 '],
    'crane': ['a1.2', '.1', '~1', '1:', '1:-2', '1.2-', '1.2-3-4', '1.2_3', '1 2', '1.1234567890', '1.2-1234567890', '01:1', 'a:1', ':1',
              '1:2:3', '1.2-3\n', '-1', '', '1.2é', '1.2/3'],
}


def table_checks():
    bad = 0
    for eco in ECOS:
        for s in VALID[eco]:
            if parse(eco, s) is None:
                print('should be valid', eco, repr(s))
                bad += 1
        for s in INVALID[eco]:
            if parse(eco, s) is not None:
                print('should be invalid', eco, repr(s))
                bad += 1
    return bad


if __name__ == '__main__':
    b = fixed_checks() + table_checks() + selftest()
    sys.exit(1 if b else 0)
