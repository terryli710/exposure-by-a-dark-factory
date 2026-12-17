"""Version text and order per ecosystem (stage 2 "Versions").

`parse(ecosystem, text)` returns a sort key: two versions are the same version
exactly when their keys are equal, and one is older exactly when its key is
smaller. Keys are only ever compared within one ecosystem. Text that is not a
version of the ecosystem, or is longer than 64 characters, raises Invalid.
"""
import functools
import re

ECOSYSTEMS = ("plain", "wren", "heron", "crane")
MAX_LEN = 64

_NUM = r"(?:0|[1-9][0-9]{0,8})"
_PLAIN = re.compile(rf"({_NUM})\.({_NUM})\.({_NUM})")
_IDS = r"[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*"
_WREN = re.compile(rf"({_NUM})\.({_NUM})\.({_NUM})(?:-({_IDS}))?(?:\+({_IDS}))?")
_NUM_ONLY = re.compile(_NUM)
_HERON = re.compile(
    rf"(?:({_NUM})!)?({_NUM}(?:\.{_NUM}){{0,4}})(?:(a|b|rc)({_NUM})|\.(post|dev)({_NUM}))?")
_CRANE = re.compile(rf"(?:({_NUM}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?")
_LONG_DIGITS = re.compile(r"[0-9]{10}")
_HERON_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}


class Invalid(Exception):
    """Not a version of the ecosystem."""


def parse(ecosystem, text):
    if not isinstance(text, str) or len(text) > MAX_LEN:
        raise Invalid("invalid version")
    return _parse_valid_length(ecosystem, text)


@functools.lru_cache(maxsize=1 << 16)   # scans repeat the same texts; keys are immutable
def _parse_valid_length(ecosystem, text):
    return _PARSERS[ecosystem](text)


def _plain(text):
    m = _PLAIN.fullmatch(text)
    if not m:
        raise Invalid("invalid plain version")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _wren(text):
    m = _WREN.fullmatch(text)
    if not m:
        raise Invalid("invalid wren version")
    core = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if m.group(4) is None:
        return core + ((1,),)                # no pre-release: newer than any pre-release
    ids = []
    for ident in m.group(4).split("."):
        if ident.isdigit():
            if not _NUM_ONLY.fullmatch(ident):
                raise Invalid("numeric pre-release identifier must be a number")
            ids.append((1, int(ident)))      # numeric: newer than alphanumeric
        else:
            ids.append((0, ident))
    return core + ((0, tuple(ids)),)        # build metadata (group 5) is ignored


def _heron(text):
    m = _HERON.fullmatch(text)
    if not m:
        raise Invalid("invalid heron version")
    epoch = int(m.group(1)) if m.group(1) else 0
    release = [int(x) for x in m.group(2).split(".")]
    while len(release) > 1 and release[-1] == 0:
        release.pop()                         # the shorter one is taken as followed by zeros
    if release == [0]:
        release = []
    kind, num = None, 0
    if m.group(3):
        kind, num = m.group(3), int(m.group(4))
    elif m.group(5):
        kind, num = m.group(5), int(m.group(6))
    return (epoch, tuple(release), _HERON_RANK[kind], num)


# crane: each part becomes a fixed number of (non-digit run, digit run) pairs, so
# that a missing run compares as an empty one (empty non-digit run, digit run 0).
_PAIRS = MAX_LEN + 2
_END = 1                                       # end of a non-digit run
_EMPTY_PAIR = ((_END,), 0)
_RUNS = re.compile(r"([^0-9]*)([0-9]*)")


def _char_weight(c):
    if c == "~":
        return 0
    if c == ".":
        return 1000
    if c == "+":
        return 1001
    return 2 + ord(c)                        # letters, as strings


def _crane_part(text):
    pairs = []
    pos = 0
    while pos < len(text):
        m = _RUNS.match(text, pos)
        nd, dg = m.group(1), m.group(2)
        pairs.append((tuple(_char_weight(c) for c in nd) + (_END,), int(dg) if dg else 0))
        pos = m.end()
    pairs.extend([_EMPTY_PAIR] * (_PAIRS - len(pairs)))
    return tuple(pairs)


def _crane(text):
    m = _CRANE.fullmatch(text)
    if not m or _LONG_DIGITS.search(text):
        raise Invalid("invalid crane version")
    epoch = int(m.group(1)) if m.group(1) else 0
    return (epoch, _crane_part(m.group(2)), _crane_part(m.group(3) or "0"))


_PARSERS = {"plain": _plain, "wren": _wren, "heron": _heron, "crane": _crane}
