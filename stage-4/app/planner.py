"""Daily patch planning (spec §10, rules 3 and 4 of §1, quality per §11).

Candidates are (deployment, package) pairs where the deployment's windows include
the plan's day, no freeze covers that day, and some released, unyanked version
newer than the one it runs lies outside every range of at least one open exposure
on that pair (closes it).

Slots (stage 2, ruling Q4): upgrades of a non-plain package to the same version
share one slot; each plain upgrade is its own slot. Candidates are grouped into
units by their best version, ranked by the summed benefit, and placed while slots
are left. With requirements (stage 3, rulings P2/P3) an upgrade may need other
upgrades of the same deployment with it, so each pair is placed through
rule3.DepSearch, which adds only sets rule 3 allows. Then zero-cost joins, then a
completion pass for rule 4 (`_complete`): while slots are left, every candidate
pair not on the plan is asked for any allowed set that closes an exposure, by an
exact per-deployment search (complete.Solver; DECISIONS.md "Rule 4 completion").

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
displace an upgrade that closes an exposure (rule 4), and they obey rule 3 (each
is added alone, only when its requirement checks hold with the plan).
"""
import time
from bisect import bisect_left, bisect_right

import numpy as np

from .complete import Solver
from .rule3 import Build, DepSearch, Exhausted
from .timeline import fix_days

LOOKAHEAD = 7


MAX_GAP = 200   # longer than any quarter; keeps horizons (and their sums) small


def _next_gap(dep, day):
    """Days until the deployment can next be upgraded: the next day after `day`
    that is in its windows and not frozen (at most MAX_GAP). Freezes are merged
    spans, so this does not grow with the number of freezes (stage-2 note N1)."""
    wins = set(dep.windows)
    c = day + 1
    while c - day < MAX_GAP:
        until = dep.frozen_until(c)
        if until is not None:
            c = until + 1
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
            for intro, fixed in (adv.ranges if adv.withdrawn_day is None else ()):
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
            # a withdrawn advisory exposes nothing (stage 4)
            self.per_day.append(adv.severity * ex if adv.withdrawn_day is None else 0)
            self.new_fix_by.append(day + fix_days(adv.severity))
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

    def cover(self, ids):
        """For each release index: how many of the advisories `ids` contain it."""
        got = self._cover.get(ids)
        if got is None:
            has = np.zeros(len(self.adv_ids), dtype=np.float64)
            has[[self.adv_index[a] for a in ids]] = 1.0
            got = self.spread(has)
            self._cover[ids] = got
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
            # stage 4 "Accepted risk": rule 4 does not count an exposure accepted today
            advs = {a: o for a, o in advs.items()
                    if state.accepted_until(dep_id, a, day) is None}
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
            cover = view.cover(tuple(sorted(advs)))[start:]
            allowed = (cover < len(advs) - 0.5) & view.unyanked[start:]
            if not allowed.any():
                continue
            new_w, new_spread = view.new_cost(horizon)
            # open exposures keep their own fix-by day when the new version still holds them
            delta = np.zeros(len(view.adv_ids), dtype=np.float64)
            before = 0
            for adv_id, opened in advs.items():
                i = view.adv_index[adv_id]
                fix_by = opened + fix_days(state.advisories[adv_id].severity)
                h = horizon_weight(view.per_day[i], day, horizon, fix_by)
                before += h
                delta[i] = h - new_w[i]
            cost = (new_spread + view.spread(delta))[start:]
            out.append((dep, pkg, before, np.where(allowed, cost, np.inf), start))
    return out




# Search limits. They only protect the one-second limit on POST /plans; see
# DECISIONS.md "Rule 4" for the plan when one stops a search.
TRY_VERSIONS = 3          # best versions of a pair tried in the ranked phase
PLACE_NODES = 2000        # nodes for placing one pair in the ranked and join phases
RANKED_SECONDS = 0.25     # ranked phase and joins end this long after the plan started
QUICK_NODES = 16          # forced-move nodes for a pair before the exact search takes it
# Only a safety net for the one-second limit: DECISIONS.md "Rule 4" and D4.8 show what
# it takes to reach it and what the plan is then. Kept at 0.7 s: 0.6 s cost csp4 cases
# (D4.8); a request queued behind a plan on the global lock still answers inside 1 s.
COMPLETE_SECONDS = 0.7


def _version_order(masked):
    """Indices of the allowed versions, least weight left first; ties: newest."""
    idx = np.flatnonzero(masked < np.inf)
    keys = masked[idx]
    return idx[np.lexsort((-idx, keys))]


class _Planner:
    def __init__(self, state, day, slots):
        self.state = state
        self.day = day
        self.slots = slots
        self.build = Build(state, slots)
        self.searches = {}
        self.start = time.monotonic()

    def search_for(self, dep):
        s = self.searches.get(dep.id)
        if s is None:
            s = self.searches[dep.id] = DepSearch(self.state, dep, self.build)
        return s

    def add(self, dep, members):
        self.build.add(dep.id, members)
        self.searches.pop(dep.id, None)

    def place(self, dep, pkg, versions, max_cost, nodes):
        """Add the first allowed set moving pkg to one of `versions`; True when added."""
        build = self.build
        build.nodes, build.limit = 0, nodes
        build.deadline = self.start + RANKED_SECONDS
        if time.monotonic() > build.deadline:
            return False
        try:
            got = self.search_for(dep).find(pkg, versions, max_cost)
        except Exhausted:
            got = None
        if got is None:
            return False
        self.add(dep, got)
        return True


def plan(state, day, slots):
    """Rule 3: only allowed sets are added (rule3.DepSearch), in window, not frozen.
    Rule 4: after the ranked phases, a completion pass adds, while slots are left,
    any allowed set that closes an open exposure the plan leaves open."""
    if slots == 0:
        return []
    start = time.monotonic()
    pairs = _candidates(state, day)
    p = _Planner(state, day, slots)
    p.start = start
    orders = [_version_order(masked) for _dep, _pkg, _before, masked, _start in pairs]
    _ranked(p, pairs, orders)
    _joins(p, pairs, orders)
    _complete(p, pairs, orders)
    if p.build.used < slots:
        _preventive(p)
    return [{"deployment_id": d, "ecosystem": pkg[0], "package": pkg[1],
             "version": state.release_text[pkg][v]} for d, pkg, v in p.build.upgrades()]


def _ranked(p, pairs, orders):
    """Stage-2 order: each pair's best version, grouped by slot, ranked by the
    weight the slot removes; each pair is placed with the upgrades it forces."""
    state = p.state
    units = {}                                    # slot key -> [benefit, [(pair, order)]]
    for pair, order in zip(pairs, orders):
        dep, pkg, before, masked, start = pair
        best = float(masked[order[0]])
        ver = state.releases[pkg][start + int(order[0])]
        unit = units.setdefault(_slot_key(dep.id, pkg, ver), [0, [], []])
        unit[0] += dep.criticality * (before - int(round(best)))
        unit[1].append((pair, order))
        unit[2].append((dep.id, pkg, ver))
    ranked = sorted(units.values(), key=lambda u: (-u[0], min(u[2])))
    for _benefit, members, _ in ranked:
        if p.build.used >= p.slots:
            break
        for (dep, pkg, _before, _masked, start), order in members:
            if p.build.taken(dep.id, pkg):
                continue
            rel = state.releases[pkg]
            versions = [rel[start + int(i)] for i in order[:TRY_VERSIONS]]
            p.place(dep, pkg, versions, p.slots - p.build.used, PLACE_NODES)


def _joins(p, pairs, orders):
    """Pairs left out that can join a version already in the plan (no extra slot),
    when that version is allowed for them and removes weight."""
    in_plan = {}
    for pkg, ver in p.build.units:
        in_plan.setdefault(pkg, set()).add(ver)
    for (dep, pkg, before, masked, start), _order in zip(pairs, orders):
        if p.build.taken(dep.id, pkg) or pkg not in in_plan:
            continue
        rel = p.state.releases[pkg]
        best = None
        for ver in sorted(in_plan[pkg]):
            j = bisect_left(rel, ver) - start
            if 0 <= j < len(masked) and masked[j] < np.inf:
                gain = before - float(masked[j])
                if gain > 0 and (best is None or gain > best[0]):
                    best = (gain, ver)
        if best is not None:
            p.place(dep, pkg, [best[1]], 0, PLACE_NODES)


def _complete(p, pairs, orders):
    """Rule 4 (P3): while slots are left, every (deployment in window, package with
    an open exposure some allowed version closes) not yet upgraded is searched for
    any allowed set that closes one. A pair found without such a set stays without
    one when more upgrades are added (DECISIONS.md), so one pass is enough.

    First pass: every pair gets a short forced-move search (rule3.DepSearch, complete
    when it ends within QUICK_NODES). Second pass: the pairs it did not settle go to the
    exact search (complete.Solver), deployments with fewer packages first, so that one
    hard deployment cannot use the time of easy ones. Deployments that run the same
    versions with the same plan upgrades share one Solver. Every set is checked against
    rule 3 (rule3.DepSearch.violation) before it is added."""
    build = p.build
    build.deadline = p.start + COMPLETE_SECONDS
    rest = []
    deferred = set()     # (packages run, plan upgrades there, plan units) sent to pass two
    try:
        for n, ((dep, pkg, _before, _masked, start), order) in enumerate(zip(pairs, orders)):
            room = p.slots - build.used
            if room <= 0:
                return
            if build.taken(dep.id, pkg):
                continue
            rel = p.state.releases[pkg]
            closing = [rel[start + int(i)] for i in order]
            key = _question_key(build, dep)
            if key in deferred:      # the same question shape already needs the exact search
                rest.append((len(dep.packages), n, dep, pkg, closing))
                continue
            s = p.search_for(dep)
            build.nodes, build.limit = 0, QUICK_NODES
            try:
                got = s.find(pkg, s.distinct(pkg, closing, s.fixed), room)
            except Exhausted:
                if time.monotonic() > build.deadline:
                    raise
                deferred.add(key)
                rest.append((len(dep.packages), n, dep, pkg, closing))
                continue
            if got is not None:
                _add_checked(p, dep, got)
        rest.sort(key=lambda t: (t[0], t[1]))
        solvers = {}     # (packages run, plan upgrades there, plan units) -> Solver
        shared = {}
        requirers = _requirers(p.state) if rest else None
        for _size, _n, dep, pkg, closing in rest:
            room = p.slots - build.used
            if room <= 0:
                return
            if build.taken(dep.id, pkg):
                continue
            key = _question_key(build, dep)
            solver = solvers.get(key)
            if solver is None:
                solver = solvers[key] = Solver(p.state, dep, build, requirers,
                                               build.deadline, shared)
            got = solver.find(pkg, closing, room)
            if got is not None:
                _add_checked(p, dep, got)
    except Exhausted:
        return   # the safety net; see DECISIONS.md "Rule 4": rule 3 still holds


def _question_key(build, dep):
    """Deployments with equal keys ask the completion the same question: the same
    versions run, the same plan upgrades there, and the same number of plan units."""
    fixed = build.assign.get(dep.id, {})
    return (frozenset(dep.packages.items()), frozenset(fixed.items()), len(build.units))


def _add_checked(p, dep, got):
    """Add a set the completion found, after rule 3's own check on it: newer, unyanked
    versions, requirements and slots (never trusting the search for rule 3)."""
    st = p.state
    for pkg, ver in got.items():
        if ver <= dep.packages[pkg] or ver in st.yanked.get(pkg, ()):
            return
    s = p.search_for(dep)
    if (s.violation({**s.fixed, **got}) is not None
            or p.build.used + p.build.cost(got) > p.slots):
        return
    p.add(dep, got)


def _requirers(state):
    """package -> packages with some release that requires it."""
    out = {}
    for x, by_ver in state.requires.items():
        for reqs in by_ver.values():
            for y, _r in reqs:
                out.setdefault(y, set()).add(x)
    return out


def _preventive(p):
    """Spare slots: for (deployment in window and not frozen, package it runs) pairs
    not yet upgraded, the package's newest unyanked release when it is newer than
    the one run, no advisory holds it, and rule 3 allows it alone. Ranked by
    criticality x (advisories known on the package + 1) x days to the deployment's
    next window, summed over the upgrades sharing a slot; ties by the first member."""
    state, day, build = p.state, p.day, p.build
    weekday = day % 7
    units = {}
    for dep_id in state.dep_order:
        dep = state.deployments[dep_id]
        if weekday not in dep.windows or dep.frozen(day):
            continue
        gap = _next_gap(dep, day)
        for pkg, cur in dep.packages.items():
            if build.taken(dep_id, pkg):
                continue
            target = _newest_unyanked(state, pkg)
            if target is None or target <= cur or state.advisories_holding(pkg, target):
                continue
            score = dep.criticality * (len(state.adv_by_pkg.get(pkg, ())) + 1) * gap
            unit = units.setdefault(_slot_key(dep_id, pkg, target), [0, []])
            unit[0] += score
            unit[1].append((dep_id, pkg, target))
    ranked = sorted(units.values(), key=lambda u: (-u[0], min(u[1])))
    for _, members in ranked:
        for dep_id, pkg, target in members:
            if build.taken(dep_id, pkg) or build.cost({pkg: target}) > p.slots - build.used:
                continue
            s = p.search_for(state.deployments[dep_id])
            trial = dict(s.fixed)
            trial[pkg] = target
            if s.violation(trial) is None:
                p.add(state.deployments[dep_id], {pkg: target})
        if build.used >= p.slots:
            break


def _newest_unyanked(state, pkg):
    rel = state.releases.get(pkg)
    if not rel:
        return None
    yanked = state.yanked.get(pkg, ())
    for ver in reversed(rel):
        if ver not in yanked:
            return ver
    return None
