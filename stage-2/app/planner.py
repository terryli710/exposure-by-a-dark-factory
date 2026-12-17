"""Daily patch planning (spec §10, rules 3 and 4 of §1, quality per §11).

Candidates are (deployment, package) pairs where the deployment's windows include
the plan's day and some released version newer than the one it runs lies outside
every range of at least one open exposure on that pair (closes it). Every such
pair is a candidate, so the plan is short of `slots` only when none is left
(rule 4).

Each pair is valued over a horizon of D = gap + LOOKAHEAD days, where gap is the
number of days to the deployment's next window: the weight an upgrade removes
over those days (exposures it closes, minus exposures the new version opens,
with the 5x factor on days past a fix-by day). The version is the allowed one
with the least weight left over the horizon (ties: newest); pairs are ranked by
weight removed. See DECISIONS.md for how the horizon was chosen.

When every candidate fits and slots are left over, the spare slots move packages
of deployments in window to the newest release that no advisory holds
(prevention: an advisory published later cannot open an exposure that waits for
the deployment's next window). These come after all candidates, so they never
displace an upgrade that closes an exposure (rule 4), and they obey rule 3.
"""
from bisect import bisect_left, bisect_right

import numpy as np

from .state import fix_by_for
from .validate import vstr

LOOKAHEAD = 7


def _next_gap(windows, day):
    wins = set(windows)
    for k in range(1, 8):
        if (day + k) % 7 in wins:
            return k
    return 7


def horizon_weight(per_day, day, horizon, fix_by):
    """Sum over the days day..day+horizon-1 of per_day x (5 if the day > fix_by else 1)."""
    last = day + horizon - 1
    late = max(0, min(horizon, last - fix_by))
    return per_day * (horizon + 4 * late)


class _PackageView:
    """Release index intervals of every advisory of one package, for one plan."""

    def __init__(self, state, pkg, day):
        self.day = day
        self.rel = state.releases[pkg]
        n = len(self.rel)
        self.n = n
        self.adv_ids = list(state.adv_by_pkg.get(pkg, ()))
        self.adv_index = {a: i for i, a in enumerate(self.adv_ids)}
        lo, hi, owner = [], [], []
        self.per_day = []      # severity x exploited factor, per advisory (criticality 1)
        self.new_fix_by = []   # fix-by day of an exposure opened today
        for i, adv_id in enumerate(self.adv_ids):
            adv = state.advisories[adv_id]
            spans = []
            for intro, fixed in adv.ranges:
                a = 0 if intro is None else bisect_left(self.rel, intro)
                b = n if fixed is None else bisect_left(self.rel, fixed)
                if a < b:
                    spans.append((a, b))
            spans.sort()
            merged = []
            for a, b in spans:
                if merged and a <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], b)
                else:
                    merged.append([a, b])
            for a, b in merged:
                lo.append(a)
                hi.append(b)
                owner.append(i)
            ex = 10 if adv.exploited_day is not None and adv.exploited_day <= day else 1
            self.per_day.append(adv.severity * ex)
            self.new_fix_by.append(fix_by_for(day, adv.severity))
        self.lo = np.array(lo, dtype=np.int64)
        self.hi = np.array(hi, dtype=np.int64)
        self.owner = np.array(owner, dtype=np.int64)
        self._cover = {}
        self._new = {}

    def spread(self, adv_weights):
        """Sum of adv_weights of the advisories containing each release index."""
        if len(self.lo) == 0:
            return np.zeros(self.n, dtype=np.float64)
        w = adv_weights[self.owner]
        d = (np.bincount(self.lo, weights=w, minlength=self.n + 1)
             - np.bincount(self.hi, weights=w, minlength=self.n + 1))
        return np.cumsum(d[: self.n])

    def cover(self, cur_index):
        """For each release index: how many advisories containing cur also contain it."""
        got = self._cover.get(cur_index)
        if got is None:
            inside = (self.lo <= cur_index) & (cur_index < self.hi)
            has = np.zeros(len(self.adv_ids), dtype=np.float64)
            has[self.owner[inside]] = 1.0
            got = self.spread(has)
            self._cover[cur_index] = got
        return got

    def new_cost(self, horizon):
        """(per-advisory weight as a new exposure, its spread over releases) for a horizon."""
        got = self._new.get(horizon)
        if got is None:
            w = np.array([horizon_weight(m, self.day, horizon, f)
                          for m, f in zip(self.per_day, self.new_fix_by)], dtype=np.float64)
            got = (w, self.spread(w))
            self._new[horizon] = got
        return got


def plan(state, day, slots):
    if slots == 0:
        return []
    weekday = day % 7
    views = {}
    candidates = []
    for dep_id in state.dep_order:
        dep = state.deployments[dep_id]
        if weekday not in dep.windows:
            continue
        horizon = _next_gap(dep.windows, day) + LOOKAHEAD
        for pkg, advs in state.open[dep_id].items():
            if not advs:
                continue
            rel = state.releases[pkg]
            cur = dep.packages[pkg]
            start = bisect_right(rel, cur)
            if start >= len(rel):
                continue
            view = views.get(pkg)
            if view is None:
                view = views[pkg] = _PackageView(state, pkg, day)
            cover = view.cover(bisect_left(rel, cur))[start:]
            allowed = cover < len(advs) - 0.5
            if not allowed.any():
                continue
            new_w, new_spread = view.new_cost(horizon)
            # open exposures keep their own fix-by day when the new version still holds them
            delta = np.zeros(len(view.adv_ids), dtype=np.float64)
            before = 0
            for adv_id, exp in advs.items():
                i = view.adv_index[adv_id]
                h = horizon_weight(view.per_day[i], day, horizon, exp.fix_by)
                before += h
                delta[i] = h - new_w[i]
            cost = (new_spread + view.spread(delta))[start:]
            masked = np.where(allowed, cost, np.inf)
            best = float(masked.min())
            idx = int(np.flatnonzero(masked == best)[-1])   # ties: newest
            benefit = dep.criticality * (before - int(round(best)))
            candidates.append((-benefit, dep_id, pkg, rel[start + idx]))
    candidates.sort(key=lambda c: (c[0], c[1], c[2]))
    chosen = candidates[:slots]
    spare = slots - len(chosen)
    if spare > 0:
        chosen += _preventive(state, day, {(c[1], c[2]) for c in chosen}, spare)
    chosen.sort(key=lambda c: (c[1], c[2]))
    return [{"deployment_id": d, "package": p, "version": vstr(v)} for _, d, p, v in chosen]


def _preventive(state, day, taken, spare):
    """Up to `spare` upgrades, for (deployment in window, package it runs) pairs not in
    `taken`, to the package's newest release when it is newer than the one run and no
    advisory holds it. Ranked by criticality x (advisories known on the package + 1) x
    days to the deployment's next window; ties by deployment_id, package."""
    weekday = day % 7
    out = []
    for dep_id in state.dep_order:
        dep = state.deployments[dep_id]
        if weekday not in dep.windows:
            continue
        gap = _next_gap(dep.windows, day)
        for pkg, cur in dep.packages.items():
            if (dep_id, pkg) in taken:
                continue
            rel = state.releases.get(pkg)
            if not rel or rel[-1] <= cur or state.advisories_holding(pkg, rel[-1]):
                continue
            score = dep.criticality * (len(state.adv_by_pkg.get(pkg, ())) + 1) * gap
            out.append((-score, dep_id, pkg, rel[-1]))
    out.sort(key=lambda c: (c[0], c[1], c[2]))
    return out[:spare]
