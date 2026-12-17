"""Oracle of stage-2 "Versions": parsing and order for plain, wren, heron and crane.

parse(eco, text) returns a sort key or None when the text is not a version of that ecosystem.
Keys of one ecosystem compare with <, ==, > exactly as the specification orders versions; two
texts are "the same version" when their keys are equal. Written from stage-2.md only.
"""
import functools
import re

ECOSYSTEMS = ("plain", "wren", "heron", "crane")
NUM = r"(?:0|[1-9][0-9]{0,8})"

_PLAIN = re.compile(r"^(%s)\.(%s)\.(%s)$" % (NUM, NUM, NUM))
_WREN = re.compile(r"^(%s)\.(%s)\.(%s)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
                   % (NUM, NUM, NUM))
_HERON = re.compile(r"^(?:(%s)!)?(%s(?:\.%s){0,4})(?:(a|b|rc)(%s)|\.(post|dev)(%s))?$" % (NUM, NUM, NUM, NUM, NUM))
_CRANE = re.compile(r"^(?:(%s):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?$" % NUM)
_DIGITS = re.compile(r"[0-9]+")


def _plain(t):
    m = _PLAIN.match(t)
    return None if m is None else tuple(int(x) for x in m.groups())


def _wren(t):
    m = _WREN.match(t)
    if m is None:
        return None
    pre = m.group(4)
    if pre is None:
        tail = (1,)
    else:
        ids = []
        for i in pre.split("."):
            if i.isdigit():
                if not re.fullmatch(NUM, i):
                    return None          # a numeric pre-release identifier must be a number
                ids.append((1, int(i)))  # numeric is newer than alphanumeric
            else:
                ids.append((0, i))
        tail = (0, tuple(ids))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), tail)


_SUFFIX_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}


def _heron(t):
    m = _HERON.match(t)
    if m is None:
        return None
    epoch = int(m.group(1) or 0)
    rel = [int(x) for x in m.group(2).split(".")]
    rel += [0] * (5 - len(rel))
    kind = m.group(3) or m.group(5)
    num = int(m.group(4) or m.group(6) or 0)
    return (epoch, tuple(rel), _SUFFIX_RANK[kind], num)


def _char_key(c):
    if c == "~":
        return (0,)
    if c.isalpha():
        return (2, ord(c))
    if c == ".":
        return (3,)
    return (4,)          # "+"


_END = (1,)


def _runs(part):
    """Alternating runs: non-digits, digits, non-digits, ... (each perhaps empty)."""
    out, pos = [], 0
    for m in _DIGITS.finditer(part):
        out.append(part[pos:m.start()])
        out.append(m.group())
        pos = m.end()
    out.append(part[pos:])
    out.append("")
    return out


def _part_key(part):
    """A canonical key: trailing runs equal to empty ones are dropped so equal versions get equal keys."""
    keys = []
    for i, r in enumerate(_runs(part)):
        if i % 2 == 0:
            keys.append(tuple(_char_key(c) for c in r) + (_END,))
        else:
            keys.append(int(r) if r else 0)
    while keys and keys[-1] in ((_END,), 0):
        keys.pop()
    return keys


def _cmp_parts(a, b):
    n = max(len(a), len(b))
    for i in range(n):
        empty = (_END,) if i % 2 == 0 else 0
        x = a[i] if i < len(a) else empty
        y = b[i] if i < len(b) else empty
        if x != y:
            return -1 if x < y else 1
    return 0


class CraneKey:
    __slots__ = ("epoch", "up", "rev")

    def __init__(self, epoch, up, rev):
        self.epoch, self.up, self.rev = epoch, up, rev

    def _cmp(self, o):
        if self.epoch != o.epoch:
            return -1 if self.epoch < o.epoch else 1
        return _cmp_parts(self.up, o.up) or _cmp_parts(self.rev, o.rev)

    def __lt__(self, o): return self._cmp(o) < 0
    def __le__(self, o): return self._cmp(o) <= 0
    def __gt__(self, o): return self._cmp(o) > 0
    def __ge__(self, o): return self._cmp(o) >= 0
    def __eq__(self, o): return self._cmp(o) == 0
    def __hash__(self): return hash((self.epoch, tuple(map(str, self.up)), tuple(map(str, self.rev))))
    def __repr__(self): return "CraneKey(%r,%r,%r)" % (self.epoch, self.up, self.rev)


def _crane(t):
    m = _CRANE.match(t)
    if m is None:
        return None
    up, rev = m.group(2), m.group(3) if m.group(3) is not None else "0"
    if any(len(d) > 9 for d in _DIGITS.findall(up + "." + rev)):
        return None
    return CraneKey(int(m.group(1) or 0), _part_key(up), _part_key(rev))


_PARSERS = {"plain": _plain, "wren": _wren, "heron": _heron, "crane": _crane}


@functools.lru_cache(maxsize=None)
def parse(eco, text):
    if not isinstance(text, str) or len(text) > 64:
        return None
    return _PARSERS[eco](text)


def key(eco, text):
    k = parse(eco, text)
    assert k is not None, (eco, text)
    return k


def in_range(eco, v, r):
    k = key(eco, v)
    if r["introduced"] is not None and k < key(eco, r["introduced"]):
        return False
    if r["fixed"] is not None and not k < key(eco, r["fixed"]):
        return False
    return True


def in_ranges(eco, v, ranges):
    return any(in_range(eco, v, r) for r in ranges)
