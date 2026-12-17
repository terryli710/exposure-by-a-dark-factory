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
`resume` for a late scan: the runs that ended before the late scan's moment stay as
they are, and the rest is worked out again from that moment on, at most 14 days of
scans. The tests check that every way gives the same runs as `runs_of`.

The state adds a seventh field to a run it keeps: its place in the deployment's list
of runs (LOC, reads.py).
"""
from bisect import bisect_left

ADV, PKG, START_DAY, START_SEQ, END_DAY, END_SEQ, LOC = range(7)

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

    def key(self):
        return (self.day, self.seq)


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


def resume(scans, keys, m, before, adv_by_pkg, advisories, holding, pkg_event):
    """The runs of one deployment from moment m on. scans/keys: its scans and their
    (day, seq) in moment order; before: {advisory id: run} for the runs that hold just
    before m, which go on with their start; holding(pkg, version): the ids of the
    advisories that cover it now (a list with a `set`); pkg_event: package -> moment of
    the last event of its advisories. Returns new run lists (six fields)."""
    i0 = bisect_left(keys, m)
    prev = scans[i0 - 1].packages if i0 else {}
    window = scans[i0:]
    pkgs = set(prev)
    for s in window:
        pkgs.update(s.packages)
    runs = []
    for pkg in pkgs:
        adv_ids = adv_by_pkg.get(pkg)
        if not adv_ids:
            continue
        v0 = last = prev.get(pkg)
        changes = []
        for s in window:
            v = s.packages.get(pkg)
            if v != last:
                changes.append((s.day, s.seq, v))
                last = v
        if changes and pkg_event[pkg] < m:
            # no advisory of pkg changed from m on: they cover then what they cover now
            _step(runs, pkg, changes, v0, before, holding)
            continue
        for adv_id in adv_ids:
            events = advisories[adv_id].events
            j0 = len(events)
            while j0 and events[j0 - 1].key() >= m:
                j0 -= 1
            run = before.get(adv_id)
            if not changes and j0 == len(events):     # nothing changes from m on
                if run is not None:
                    runs.append([adv_id, pkg, run[START_DAY], run[START_SEQ], None, None])
                continue
            rng0 = events[j0 - 1].ranges if j0 else None
            _merge(runs, adv_id, pkg, changes, events, None, j0, v0, rng0, run)
    return runs


def _step(runs, pkg, changes, v0, before, holding):
    """Append the runs on pkg from the version changes on, by the advisories that
    cover each version (only the advisories that differ are touched)."""
    cur = {}
    last = holding(pkg, v0) if v0 is not None else None
    for a in last or ():
        r = before[a]
        cur[a] = (r[START_DAY], r[START_SEQ])
    for d, s, v in changes:
        new = holding(pkg, v) if v is not None else None
        if new is last:
            continue
        last = new
        if new is None:
            new, keep = (), ()
        else:
            keep = new.set
        for a in [a for a in cur if a not in keep]:
            sd, ss = cur.pop(a)
            runs.append([a, pkg, sd, ss, d, s])
        for a in new:
            if a not in cur:
                cur[a] = (d, s)
    for a, (sd, ss) in cur.items():
        runs.append([a, pkg, sd, ss, None, None])


def _merge(runs, adv_id, pkg, changes, events, upto, j=0, v=None, rng=None, run=None):
    """Append adv_id's runs on pkg from the version changes and the advisory's events
    from events[j] on; v, rng: the version and ranges before them; run: the run that
    holds before them (None: none holds)."""
    i = 0
    holding = run is not None
    start = (run[START_DAY], run[START_SEQ]) if holding else None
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
