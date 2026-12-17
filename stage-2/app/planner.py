"""Daily patch planning (spec §10, rules 3 and 4 of §1, quality per §11).

Candidates are (deployment, package) pairs where the deployment's windows include
the plan's day, no freeze covers that day, and some released, unyanked version
newer than the one it runs lies outside every range of at least one open exposure
on that pair (closes it).

Slots (stage 2, ruling Q4): upgrades of a non-plain package to the same version
share one slot; each plain upgrade is its own slot. Candidates are grouped into
units (one slot each), ranked by the summed benefit, and taken while slots are
left. A unit always fits in one slot, so the plan is short of `slots` only when
every candidate is on it (rule 4). Remaining candidates whose chosen version is
already a chosen unit's target join that unit at no slot cost.

Each pair is valued over a horizon of D = gap + LOOKAHEAD days, where gap is the
number of days to the deployment's next window that is not frozen: the weight an upgrade removes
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

LOOKAHEAD = 7


MAX_GAP = 200   # longer than any quarter; keeps horizons (and their sums) small


def _next_gap(dep, day):
    """Days until the deployment can next be upgraded: the next day after `day`
    that is in its windows and not frozen (at most MAX_GAP)."""
    wins = set(dep.windows)
    c = day + 1
    while c - day < MAX_GAP:
        covering = [b for a, b in dep.freezes if a <= c <= b]
        if covering:
            c = max(covering) + 1
        elif c % 7 in wins:
            return c - day
        else:
            c += 1
    return MAX_GAP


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
        yanked = state.yanked.get(pkg, ())
        self.unyanked = np.array([r not in yanked for r in self.rel], dtype=bool)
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


def _slot_key(dep_id, pkg, ver):
    """Upgrades with the same slot key share one slot (stage 2 "Plans"): every
    upgrade of a plain package has its own; others share per package and version."""
    return (dep_id, pkg) if pkg[0] == "plain" else (pkg, ver)


def _candidates(state, day):
    """Every (deployment, package) pair rule 3 allows today where some allowed
    version closes an open exposure, with the horizon cost of each allowed version.
    Returns [(dep, pkg, before, masked cost over rel[start:], start)]."""
    weekday = day % 7
    views = {}
    out = []
    for dep_id in state.dep_order:
        dep = state.deployments[dep_id]
        if weekday not in dep.windows or dep.frozen(day):
            continue
        horizon = _next_gap(dep, day) + LOOKAHEAD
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
            allowed = (cover < len(advs) - 0.5) & view.unyanked[start:]
            if not allowed.any():
                continue
            new_w, new_spread = view.new_cost(horizon)
            # open exposures keep their own fix-by day when the new version still holds them
            delta = np.zeros(len(view.adv_ids), dtype=np.float64)
            before = 0
            for adv_id, opened in advs.items():
                i = view.adv_index[adv_id]
                fix_by = fix_by_for(opened, state.advisories[adv_id].severity)
                h = horizon_weight(view.per_day[i], day, horizon, fix_by)
                before += h
                delta[i] = h - new_w[i]
            cost = (new_spread + view.spread(delta))[start:]
            out.append((dep, pkg, before, np.where(allowed, cost, np.inf), start))
    return out


def plan(state, day, slots):
    """Rule 3: candidates only (in window, not frozen, newer unyanked release).
    Rule 4: units (one slot each) are taken in order of benefit until `slots` slots
    are used, so a plan using fewer slots holds every candidate pair."""
    if slots == 0:
        return []
    pairs = _candidates(state, day)
    units = {}                                    # slot key -> [benefit, [(dep, pkg, ver)]]
    for dep, pkg, before, masked, start in pairs:
        best = float(masked.min())
        idx = int(np.flatnonzero(masked == best)[-1])   # ties: newest
        ver = state.releases[pkg][start + idx]
        unit = units.setdefault(_slot_key(dep.id, pkg, ver), [0, []])
        unit[0] += dep.criticality * (before - int(round(best)))
        unit[1].append((dep.id, pkg, ver))
    ranked = sorted(units.values(), key=lambda u: (-u[0], min(u[1])))
    chosen = []
    used = 0
    for benefit, members in ranked:
        if used == slots:
            break
        used += 1
        chosen.extend(members)
    taken = {(d, p) for d, p, _ in chosen}
    chosen.extend(_joins(state, pairs, chosen, taken))
    if used < slots:
        chosen.extend(_preventive(state, day, taken, slots - used))
    chosen.sort(key=lambda c: (c[0], c[1]))
    return [{"deployment_id": d, "ecosystem": p[0], "package": p[1],
             "version": state.release_text[p][v]} for d, p, v in chosen]


def _joins(state, pairs, chosen, taken):
    """Pairs left out that can join a version already in the plan (no extra slot),
    when that version is allowed for them and removes weight."""
    in_plan = {}
    for _, pkg, ver in chosen:
        if pkg[0] != "plain":
            in_plan.setdefault(pkg, set()).add(ver)
    out = []
    for dep, pkg, before, masked, start in pairs:
        if (dep.id, pkg) in taken or pkg not in in_plan:
            continue
        rel = state.releases[pkg]
        best = None
        for ver in in_plan[pkg]:
            j = bisect_left(rel, ver) - start
            if 0 <= j < len(masked) and masked[j] < np.inf:
                gain = before - float(masked[j])
                if gain > 0 and (best is None or gain > best[0]):
                    best = (gain, ver)
        if best is not None:
            out.append((dep.id, pkg, best[1]))
            taken.add((dep.id, pkg))
    return out


def _preventive(state, day, taken, spare):
    """Up to `spare` slots of upgrades, for (deployment in window and not frozen,
    package it runs) pairs not in `taken`, to the package's newest unyanked release
    when it is newer than the one run and no advisory holds it. Ranked by
    criticality x (advisories known on the package + 1) x days to the deployment's
    next window, summed over the upgrades sharing a slot; ties by the first member."""
    weekday = day % 7
    units = {}
    for dep_id in state.dep_order:
        dep = state.deployments[dep_id]
        if weekday not in dep.windows or dep.frozen(day):
            continue
        gap = _next_gap(dep, day)
        for pkg, cur in dep.packages.items():
            if (dep_id, pkg) in taken:
                continue
            target = _newest_unyanked(state, pkg)
            if target is None or target <= cur or state.advisories_holding(pkg, target):
                continue
            score = dep.criticality * (len(state.adv_by_pkg.get(pkg, ())) + 1) * gap
            unit = units.setdefault(_slot_key(dep_id, pkg, target), [0, []])
            unit[0] += score
            unit[1].append((dep_id, pkg, target))
    ranked = sorted(units.values(), key=lambda u: (-u[0], min(u[1])))
    out = []
    for _, members in ranked[:spare]:
        out.extend(members)
    return out


def _newest_unyanked(state, pkg):
    rel = state.releases.get(pkg)
    if not rel:
        return None
    yanked = state.yanked.get(pkg, ())
    for ver in reversed(rel):
        if ver not in yanked:
            return ver
    return None
