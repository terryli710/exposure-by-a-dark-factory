"""GET /exposures and GET /summary over exposure runs (stage 3 "Reading the past",
stage 4 "Exposures over time", "Reading what was known", "Accepted risk").

A read looks at the end of day x (as_of, or the highest accepted day) as known at
`cut` (the seq of the first request with a day greater than `known`; None: as known
now). Only scans can come late, and a flag's `since` reaches back; every other request
comes at the latest moment, so a request accepted at or after `cut` has a day greater
than `known` >= x and cannot speak of day x, except a late scan (its runs are worked out
again without it) and a flag (left out by its seq).

The exposures open at the end of day x are the runs with start day <= x < end day.
Each deployment's runs are turned into numpy rows once per change of its runs, and a
read joins the rows of every deployment: the work of a read is a few vector operations
over every run, not a Python loop. Days too large for int64 (any size is allowed) take
the same steps in plain Python.
"""
from bisect import bisect_left

import numpy as np

from .timeline import ADV, END_DAY, PKG, START_DAY, fix_days, runs_of

BIG = 1 << 62            # "no end yet"; days below it go to numpy
FIX = np.array([180, 90, 30, 7], dtype=np.int64)
VIEWS = 8                # the latest views, for reads that come together
PAST = 512               # summaries of days whose end can change only by a late request


class Rows:
    """One deployment's runs as arrays, sorted by advisory id then start."""
    __slots__ = ("version", "runs", "adv", "start", "end", "eco")

    def __init__(self, st, runs, version):
        self.version = version
        self.runs = sorted(runs, key=lambda r: (r[ADV], r[START_DAY]))
        pos, ecos = st.adv_pos, st.eco_ids
        self.adv = np.fromiter((pos[r[ADV]] for r in self.runs), np.int64, len(self.runs))
        self.start = np.fromiter((r[START_DAY] for r in self.runs), np.int64, len(self.runs))
        self.end = np.fromiter((BIG if r[END_DAY] is None else r[END_DAY] for r in self.runs),
                               np.int64, len(self.runs))
        self.eco = np.fromiter((ecos.setdefault(r[PKG][0], len(ecos)) for r in self.runs),
                               np.int64, len(self.runs))


def _rows(st, dep):
    got = st.rows.get(dep.id)
    if got is None or got.version != dep.rv:
        got = st.rows[dep.id] = Rows(st, dep.runs, dep.rv)
    return got


def _small(st):
    return st.max_day < BIG


class View:
    """The exposures open at the end of day x as known at cut, in (deployment,
    advisory id) order: parallel lists dep index, run, scan of the deployment then."""

    def __init__(self, st, x, cut):
        self.x, self.cut = x, cut
        deps = [st.deployments[d] for d in st.dep_order]
        self.scans = [d.scan_at(x, cut) for d in deps]
        own = {}      # deployment index -> runs worked out without the late scans after cut
        if cut is not None:
            for i, dep in enumerate(deps):
                if dep.late and dep.changed_after(cut, x):
                    kept = [s for s in dep.scans if s.seq < cut]
                    own[i] = runs_of(kept, st.adv_by_pkg, st.advisories, upto=x)
        self.dep_i, self.runs = [], []
        if _small(st):
            self._numpy(st, deps, own)
        else:
            self._python(deps, own)

    def _numpy(self, st, deps, own):
        x = self.x
        parts = []
        for i, dep in enumerate(deps):
            rows = Rows(st, own[i], 0) if i in own else _rows(st, dep)
            if len(rows.runs):
                parts.append((i, rows))
        if not parts:
            self.eco = np.zeros(0, np.int64)
            return
        start = np.concatenate([r.start for _, r in parts])
        end = np.concatenate([r.end for _, r in parts])
        hold = np.flatnonzero((start <= x) & (end > x))
        dep_i = np.concatenate([np.full(len(r.runs), i, np.int64) for i, r in parts])
        eco = np.concatenate([r.eco for _, r in parts])
        flat = []
        for _, r in parts:
            flat.extend(r.runs)
        self.dep_i = dep_i[hold].tolist()
        self.eco = eco[hold]
        self.runs = [flat[k] for k in hold.tolist()]

    def _python(self, deps, own):
        x = self.x
        for i, dep in enumerate(deps):
            runs = own[i] if i in own else dep.runs
            for r in sorted(runs, key=lambda r: (r[ADV], r[START_DAY])):
                if r[START_DAY] <= x and (r[END_DAY] is None or r[END_DAY] > x):
                    self.dep_i.append(i)
                    self.runs.append(r)


def view(st, x, cut):
    key = (x, cut, st.writes)
    got = st.views.get(key)
    if got is None:
        got = View(st, x, cut)
        st.views[key] = got
        while len(st.views) > VIEWS:
            del st.views[next(iter(st.views))]
    return got


def read_point(st, as_of, known):
    """(day read, cut) of a read; known is already checked to be within limits."""
    x = st.max_day if as_of is None else as_of
    return x, (None if known is None else st.cut_of(known))


# ---- GET /exposures -------------------------------------------------------------
def exposure_json(st, dep, run, scan, x, cut):
    adv = st.advisories[run[ADV]]
    pkg = run[PKG]
    opened = run[START_DAY]
    fix_by = opened + fix_days(adv.severity_at(x))
    accepted = st.accepted_until(dep.id, adv.id, x)
    return {
        "deployment_id": dep.id, "advisory_id": adv.id,
        "ecosystem": pkg[0], "package": pkg[1],
        "version": scan.texts[pkg], "via": list(st.via_of(scan, x).get(pkg, ())),
        "opened_day": opened, "fix_by": fix_by,
        "exploited": adv.exploited_at(x, cut),
        "overdue": x > fix_by and accepted is None,
        "accepted_until": accepted,
    }


def list_exposures(st, dep_ids, after, limit, ecosystem=None, as_of=None, known=None):
    """dep_ids: the sorted deployment ids the caller may see (or asked for);
    after: (deployment id, advisory id) or None; ecosystem: only that one."""
    x, cut = read_point(st, as_of, known)
    v = view(st, x, cut)
    order = st.dep_order
    allowed = None if dep_ids is order else {st.dep_index[d] for d in dep_ids}
    lo = 0
    if after is not None:
        lo = bisect_left(order, after[0])
    eco = None if ecosystem is None else st.eco_ids.get(ecosystem, -1)
    start = bisect_left(v.dep_i, lo)
    out = []
    deps = st.deployments
    for k in range(start, len(v.runs)):
        i = v.dep_i[k]
        if allowed is not None and i not in allowed:
            continue
        run = v.runs[k]
        if eco is not None and run[PKG][0] != ecosystem:
            continue
        dep_id = order[i]
        if after is not None and (dep_id, run[ADV]) <= after:
            continue
        if len(out) == limit:
            return out, True
        out.append(exposure_json(st, deps[dep_id], run, v.scans[i], x, cut))
    return out, False


# ---- GET /summary -----------------------------------------------------------------
def summary(st, as_of=None, known=None):
    x, cut = read_point(st, as_of, known)
    if x == st.max_day and cut is None:
        if st.summary_cache is None:
            st.summary_cache = _summary(st, x, cut)
        return dict(st.summary_cache)
    key = (x, cut, st.history)
    if x < st.max_day:       # its end changes only by a late scan or flag (st.history)
        got = st.past.get(key)
        if got is None:
            got = st.past[key] = _summary(st, x, cut)
            while len(st.past) > PAST:
                del st.past[next(iter(st.past))]
        return dict(got)
    return _summary(st, x, cut)


def _accepted_pairs(st, x):
    pairs = set()
    for (dep_id, adv_id), spans in st.acceptances.items():
        for start, until in spans:
            if start <= x <= until:
                pairs.add((st.dep_index[dep_id], st.adv_pos[adv_id]))
                break
    return pairs


def _summary(st, x, cut):
    v = view(st, x, cut)
    advs = st.adv_list
    crit = [st.deployments[d].attrs_at(x)[0] for d in st.dep_order]
    accepted = _accepted_pairs(st, x)
    if not v.runs:
        return {"day": x, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    if not _small(st):
        return _summary_python(st, v, x, cut, crit, accepted)
    sev = np.array([a.severity_at(x) for a in advs], np.int64)
    hot = np.array([a.exploited_at(x, cut) for a in advs], bool)
    fix = FIX[(sev >= 40).astype(np.int64) + (sev >= 70) + (sev >= 90)]
    pos = st.adv_pos
    a = np.fromiter((pos[r[ADV]] for r in v.runs), np.int64, len(v.runs))
    opened = np.fromiter((r[START_DAY] for r in v.runs), np.int64, len(v.runs))
    d = np.array(v.dep_i, np.int64)
    if accepted:
        keys = d * len(advs) + a
        acc = np.isin(keys, np.array([i * len(advs) + j for i, j in accepted], np.int64))
    else:
        acc = np.zeros(len(a), bool)
    late = (x - opened > fix[a]) & ~acc
    h = hot[a]
    w = np.array(crit, np.int64)[d] * sev[a] * np.where(h, 10, 1) * np.where(late, 5, 1)
    w[acc] = 0
    return {"day": x, "open_exposures": len(v.runs), "overdue": int(late.sum()),
            "exploited_open": int(h.sum()), "risk": int(w.sum())}


def _summary_python(st, v, x, cut, crit, accepted):
    overdue = exploited = risk = 0
    for i, run in zip(v.dep_i, v.runs):
        adv = st.advisories[run[ADV]]
        sev = adv.severity_at(x)
        acc = (i, st.adv_pos[adv.id]) in accepted
        late = x > run[START_DAY] + fix_days(sev) and not acc
        hot = adv.exploited_at(x, cut)
        overdue += late
        exploited += hot
        if not acc:
            risk += crit[i] * sev * (10 if hot else 1) * (5 if late else 1)
    return {"day": x, "open_exposures": len(v.runs), "overdue": overdue,
            "exploited_open": exploited, "risk": risk}


def weight(st, dep_id, adv_id, opened, x):
    """§11 weight of an open exposure on day x (stage 4: 0 when accepted)."""
    if st.accepted_until(dep_id, adv_id, x) is not None:
        return 0
    adv = st.advisories[adv_id]
    sev = adv.severity_at(x)
    w = st.deployments[dep_id].attrs_at(x)[0] * sev
    if adv.exploited_at(x):
        w *= 10
    if x > opened + fix_days(sev):
        w *= 5
    return w
