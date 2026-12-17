"""Exposures as runs over moments (stage 4 "Exposures over time").

A moment is (day, seq): requests are ordered by `day`, and on one day by the order
the service accepted them (seq grows with every accepted request). A deployment runs,
at a moment, what its last scan up to that moment reported. An advisory has, at a
moment, the ranges of its last event up to it (publication, amendment), and covers
nothing before its publication or after its withdrawal.

An exposure of a deployment to an advisory is one run: from the moment rule 2 starts
to hold until the moment it stops (ruling S3). A run is the list
[advisory id, package, start day, start seq, end day, end seq], with end None while
it holds now. It is open at the end of day x when start day <= x and it has not ended
by then (end day > x, or no end).

`runs_of` works the runs of one deployment out from scratch. The state keeps them
up to date step by step for requests that come at the latest moment, and calls
`runs_of` for a late scan (and for `known` reads that leave late scans out); the
tests check that both ways give the same runs.
"""

ADV, PKG, START_DAY, START_SEQ, END_DAY, END_SEQ = range(6)

FIX_CHOICES = (7, 30, 90, 180)


def fix_days(severity):
    """Days from opened_day to fix_by for a severity (§9)."""
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def contains(ranges, v):
    for intro, fixed in ranges:
        if (intro is None or v >= intro) and (fixed is None or v < fixed):
            return True
    return False


class Event:
    """An advisory's ranges and severity from a moment on (publication, amendment or
    withdrawal; a withdrawn advisory covers nothing: ranges None)."""
    __slots__ = ("day", "seq", "ranges", "severity")

    def __init__(self, day, seq, ranges, severity):
        self.day = day
        self.seq = seq
        self.ranges = ranges
        self.severity = severity


def open_at(run, x):
    return run[START_DAY] <= x and (run[END_DAY] is None or run[END_DAY] > x)


def runs_of(scans, adv_by_pkg, advisories, upto=None):
    """Every run of one deployment, from its scans (in moment order) and the advisories'
    events. upto: only moments up to the end of that day count (a run still holding
    then has no end)."""
    pkgs = set()
    for s in scans:
        if upto is not None and s.day > upto:
            break
        pkgs.update(s.packages)
    runs = []
    for pkg in pkgs:
        adv_ids = adv_by_pkg.get(pkg)
        if not adv_ids:
            continue
        # the version of pkg run from each scan on, only where it changes
        changes = []
        last = ()
        for s in scans:
            if upto is not None and s.day > upto:
                break
            v = s.packages.get(pkg)
            if v != last:
                changes.append((s.day, s.seq, v))
                last = v
        for adv_id in adv_ids:
            _merge(runs, adv_id, pkg, changes, advisories[adv_id].events, upto)
    return runs


def _merge(runs, adv_id, pkg, changes, events, upto):
    i = j = 0
    v = rng = None
    holding = False
    start = None
    while i < len(changes) or j < len(events):
        if j == len(events) or (i < len(changes) and
                                (changes[i][0], changes[i][1]) < (events[j].day, events[j].seq)):
            d, s, v = changes[i]
            i += 1
        else:
            e = events[j]
            j += 1
            if upto is not None and e.day > upto:
                break
            d, s, rng = e.day, e.seq, e.ranges
        h = v is not None and rng is not None and contains(rng, v)
        if h != holding:
            if h:
                start = (d, s)
            else:
                runs.append([adv_id, pkg, start[0], start[1], d, s])
            holding = h
    if holding:
        runs.append([adv_id, pkg, start[0], start[1], None, None])
