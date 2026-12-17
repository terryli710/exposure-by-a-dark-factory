"""GET /exposures and GET /summary over exposure runs (stage 3 "Reading the past",
stage 4 "Exposures over time", "Reading what was known", "Accepted risk").

A read looks at the end of day x (as_of, or the highest accepted day) as known at
`cut` (the seq of the first request with a day greater than `known`; None: as known
now). Only scans can come late, and a flag's `since` reaches back; every other request
comes at the latest moment, so a request accepted at or after `cut` has a day greater
than `known` >= x and cannot change what is open at the end of day x, except a late
scan dated x or earlier, and a flag (left out by its seq).

The exposures open at the end of day x are the runs with start day <= x < end day.
Each deployment's runs are kept as arrays that grow with its runs (Rows), and all
deployments' arrays are joined once per change of any run (Flat): a read is a few
vector operations over every run, not a Python loop.

`known`: when a late scan comes, the state keeps the runs it replaced (every run that
ended at or after its moment, or holds) as arrays. A read at the end of day x as known
at `cut` takes, for a deployment with a late scan accepted at or after `cut` and dated
x or earlier, the runs the first such scan replaced instead of the deployment's
current runs. Proof that this is the same as a service sent only the requests before
`cut` (DECISIONS.md D4.2): a run open at the end of x has an end day greater than x, at
or after that scan's day, so it is among the runs it replaced; and everything accepted
between `cut` and that scan has a day greater than x (it is not a late scan dated x or
earlier, by the choice of the first one), so it starts runs after x and ends them after
x: it does not change which runs are open at the end of x, nor their start days.

Days are integers of any size. While every accepted day is below 2^62 the arrays hold
int64; above it they hold Python integers (numpy object arrays), with the same steps.
"""
from bisect import bisect_left

import numpy as np

from .timeline import ADV, END_DAY, START_DAY, fix_days

BIG = 1 << 62            # "no end yet" in int64 arrays; every accepted day is below it
INF = float("inf")       # the same in object arrays
FIX = np.array([180, 90, 30, 7], dtype=np.int64)
VIEWS = 8                # the latest views, for reads that come together
PAST = 512               # summaries of days whose end can change only by a late request


def _small(st):
    return st.max_day < BIG


def arrays_of(st, runs):
    """(advisory position, start day, end day) arrays of runs (end of an open run: no end)."""
    n = len(runs)
    pos = st.adv_pos
    adv = np.fromiter((pos[r[ADV]] for r in runs), np.int32, n)
    if _small(st):
        start = np.fromiter((r[START_DAY] for r in runs), np.int64, n)
        end = np.fromiter((BIG if r[END_DAY] is None else r[END_DAY] for r in runs), np.int64, n)
    else:
        start = _objects([r[START_DAY] for r in runs])
        end = _objects([INF if r[END_DAY] is None else r[END_DAY] for r in runs])
    return adv, start, end


def _objects(values):
    out = np.empty(len(values), dtype=object)
    out[:] = values
    return out


def _regime(arrays, small):
    """Arrays kept while days were small, read after they are not (or as they are)."""
    adv, start, end = arrays
    if small or start.dtype == object:
        return adv, start, end
    e = end.astype(object)
    e[end == BIG] = INF
    return adv, start.astype(object), e


class Rows:
    """One deployment's runs as arrays, by LOC; a replaced run never holds."""
    __slots__ = ("gen", "small", "n", "adv", "start", "end")

    def __init__(self, st, dep):
        self.gen = dep.gen
        self.small = _small(st)
        self.n = 0
        cap = max(64, 2 * len(dep.runs_by_loc))
        self.adv = np.zeros(cap, np.int32)
        self.start = np.zeros(cap, np.int64 if self.small else object)
        self.end = np.zeros(cap, np.int64 if self.small else object)
        dep.tracked = True
        dep.dirty = []

    def sync(self, st, dep):
        runs = dep.runs_by_loc
        n = len(runs)
        if n > len(self.adv):
            cap = 2 * n
            for name in ("adv", "start", "end"):
                old = getattr(self, name)
                new = np.zeros(cap, old.dtype)
                new[:self.n] = old[:self.n]
                setattr(self, name, new)
        no_end = BIG if self.small else INF
        if n > self.n:
            fresh = runs[self.n:n]
            if None not in fresh:
                a, s, e = arrays_of(st, fresh)
                self.adv[self.n:n], self.start[self.n:n], self.end[self.n:n] = a, s, e
            else:
                for k, r in enumerate(fresh, self.n):
                    self._put(st, k, r, no_end)
        for loc in dep.dirty:
            if loc < self.n:
                self._put(st, loc, runs[loc], no_end)
        dep.dirty = []
        self.n = n

    def _put(self, st, k, r, no_end):
        if r is None:
            self.start[k] = no_end      # never open
            self.end[k] = no_end
        else:
            self.adv[k] = st.adv_pos[r[ADV]]
            self.start[k] = r[START_DAY]
            self.end[k] = no_end if r[END_DAY] is None else r[END_DAY]


def _rows(st, dep):
    got = st.rows.get(dep.id)
    if got is None or got.gen != dep.gen or got.small != _small(st):
        got = st.rows[dep.id] = Rows(st, dep)
    got.sync(st, dep)
    return got


class Flat:
    """Every deployment's runs joined: dep index, advisory position, start, end."""
    __slots__ = ("key", "dep_i", "adv", "start", "end")

    def __init__(self, st, key):
        self.key = key
        parts = [_rows(st, st.deployments[d]) for d in st.dep_order]
        self.dep_i = np.repeat(np.arange(len(parts), dtype=np.int32), [r.n for r in parts])
        self.adv = np.concatenate([r.adv[:r.n] for r in parts] or [np.zeros(0, np.int32)])
        dt = np.int64 if _small(st) else object
        self.start = np.concatenate([r.start[:r.n] for r in parts] or [np.zeros(0, dt)])
        self.end = np.concatenate([r.end[:r.n] for r in parts] or [np.zeros(0, dt)])


def _flat(st):
    key = (st.runs_version, _small(st))
    if st.flat is None or st.flat.key != key:
        st.flat = None          # let the old arrays go before the new ones are made
        st.flat = Flat(st, key)
    return st.flat


def _ranks(st):
    """Per advisory position: its rank among advisory ids, and its ecosystem's number."""
    if st.adv_info is None or len(st.adv_info[0]) != len(st.adv_list):
        rank = np.zeros(len(st.adv_list), np.int64)
        for r, i in enumerate(sorted(range(len(st.adv_list)), key=lambda i: st.adv_list[i].id)):
            rank[i] = r
        eco = np.array([st.eco_ids.setdefault(a.package[0], len(st.eco_ids))
                        for a in st.adv_list], np.int64)
        st.adv_info = (rank, eco)
    return st.adv_info


def _holding(adv, start, end, x):
    h = np.asarray((start <= x) & (end > x), dtype=bool)
    return adv[h], start[h]


class View:
    """The exposures open at the end of day x as known at cut, in (deployment,
    advisory id) order: parallel arrays dep index, advisory position, start day; and
    the scan of each deployment then."""

    def __init__(self, st, x, cut):
        self.x, self.cut = x, cut
        deps = [st.deployments[d] for d in st.dep_order]
        self.scans = [d.scan_at(x, cut) for d in deps]
        small = _small(st)
        f = _flat(st)
        keep = np.asarray((f.start <= x) & (f.end > x), dtype=bool)
        extra = []
        if cut is not None:
            drop = np.zeros(len(deps), bool)
            for i, dep in enumerate(deps):
                if dep.snaps:
                    snap = dep.replaced_at(cut, x)
                    if snap is not None:
                        drop[i] = True
                        a, s = _holding(*_regime(snap, small), x)
                        extra.append((np.full(len(a), i, np.int32), a, s))
            if extra:
                keep &= ~drop[f.dep_i]
        idx = np.flatnonzero(keep)
        dep_i, adv, start = f.dep_i[idx], f.adv[idx], f.start[idx]
        if extra:
            dep_i = np.concatenate([dep_i] + [e[0] for e in extra])
            adv = np.concatenate([adv] + [e[1] for e in extra])
            start = np.concatenate([start] + [e[2] for e in extra])
        rank = _ranks(st)[0]
        order = np.lexsort((rank[adv], dep_i))
        self.dep_i, self.adv, self.start = dep_i[order], adv[order], start[order]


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
def exposure_json(st, dep, adv, opened, scan, x, cut):
    pkg = adv.package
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
    lo = 0 if after is None else bisect_left(order, after[0])
    k0 = int(np.searchsorted(v.dep_i, lo))
    mask = None
    if dep_ids is not order:
        allowed = np.zeros(len(order), bool)
        allowed[[st.dep_index[d] for d in dep_ids]] = True
        mask = allowed[v.dep_i[k0:]]
    if ecosystem is not None:
        eco = _ranks(st)[1]
        same = eco[v.adv[k0:]] == st.eco_ids.get(ecosystem, -1)
        mask = same if mask is None else mask & same
    idx = np.arange(k0, len(v.dep_i)) if mask is None else k0 + np.flatnonzero(mask)
    out = []
    deps, advs = st.deployments, st.adv_list
    for c in range(0, len(idx), 1024):
        chunk = idx[c:c + 1024]
        for i, a, opened in zip(v.dep_i[chunk].tolist(), v.adv[chunk].tolist(),
                                v.start[chunk].tolist()):
            dep_id, adv = order[i], advs[a]
            if after is not None and (dep_id, adv.id) <= after:
                continue
            if len(out) == limit:
                return out, True
            out.append(exposure_json(st, deps[dep_id], adv, opened, v.scans[i], x, cut))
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
    n = len(v.adv)
    if not n:
        return {"day": x, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    advs = st.adv_list
    sev = np.array([a.severity_at(x) for a in advs], np.int64)
    hot = np.array([a.exploited_at(x, cut) for a in advs], bool)
    fix = FIX[(sev >= 40).astype(np.int64) + (sev >= 70) + (sev >= 90)]
    crit = np.array([st.deployments[d].attrs_at(x)[0] for d in st.dep_order], np.int64)
    a = v.adv.astype(np.int64)
    d = v.dep_i.astype(np.int64)
    accepted = _accepted_pairs(st, x)
    if accepted:
        keys = d * len(advs) + a
        acc = np.isin(keys, np.array([i * len(advs) + j for i, j in accepted], np.int64))
    else:
        acc = np.zeros(n, bool)
    late = np.asarray((x - v.start) > fix[a], dtype=bool) & ~acc
    h = hot[a]
    w = crit[d] * sev[a] * np.where(h, 10, 1) * np.where(late, 5, 1)
    w[acc] = 0
    return {"day": x, "open_exposures": n, "overdue": int(late.sum()),
            "exploited_open": int(h.sum()), "risk": int(w.sum())}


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
