"""Rule 4 completion as an exact constraint search per deployment (stage 3 rule 4, P3;
fix request F2 on aa61f7b).

For one deployment and the plan built so far, every package the deployment runs is a
variable. Its values are "stays" (the version it runs) and every released, unyanked,
newer version it could move to; a package the plan already moves there has only that
version. Two values of packages x and y are compatible when both stay, or else when
each one's requirements on the other hold (rule 3, third sentence, P2): that is the
whole of rule 3's requirement check, pair by pair. A version that requires a package
the deployment does not run is not a value. Slot cost is the number of moved plain
packages plus new non-plain (package, version) units not already in the plan.

`Solver.find(pkg, closing, room)` answers exactly whether some allowed set moves pkg to
one of `closing` within `room` slots, and returns one. It works on the connected part
of the requirement graph around pkg (other packages stay; nothing links them to a
moved one), keeps the domains arc consistent (AC-3: every value has a compatible value
in each neighbour's domain), and searches by maintaining arc consistency: pick the
package with the fewest values left among those the "everything else stays"
assignment breaks, try its values (stay first, then free, then oldest), propagate,
and backtrack on an empty domain or when the least possible cost exceeds the room.
Versions that no check can tell apart (same requirements, same place among every
bound any release requires of the package, same slot cost) are one value: either can
replace the other in any allowed set.

Arc consistency removes, in polynomial time, every version that cannot be part of
any allowed set because of a chain of requirements that ends nowhere (the dead-chain
traps of F2). What it leaves is searched exactly; see DECISIONS.md "Rule 4" for the
bound and for the clock that only guards the one-second limit.
"""
import time
from bisect import bisect_left, bisect_right

from . import lsearch
from .cdcl import CDCL
from .rule3 import Exhausted, in_range

MAC_NODES = 200     # search nodes before a question goes to the conflict-learning search
MAC_WORK = 20000    # value checks the arc-consistent search may spend before that
LS_STEPS = 3000     # local-search steps (lsearch.py) before the conflict-learning search
LS_SECONDS = 0.05   # and at most this long for one question


class _Budget(Exception):
    pass


class _Val:
    __slots__ = ("ver", "moved", "reqs", "cost", "needs", "sig")

    def __init__(self, ver, moved, reqs, cost):
        self.ver = ver
        self.moved = moved
        self.reqs = reqs        # {required package: range}
        self.cost = cost        # slots this value adds (0 when it stays or is fixed)
        self.needs = frozenset(reqs)


def _compatible(x, a, y, b):
    if not (a.moved or b.moved):
        return True
    r = a.reqs.get(y)
    if r is not None and not in_range(r, b.ver):
        return False
    r = b.reqs.get(x)
    return r is None or in_range(r, a.ver)


class _Cover:
    """Which versions of x some value of y allows by y's own requirement on x (a value
    without one allows every version): the union of those ranges, for O(log) lookups."""
    __slots__ = ("los", "best")

    def __init__(self, x, dy):
        spans = []
        for b in dy:
            r = b.reqs.get(x)
            if r is None:
                spans.append(((0,), (1,)))
            else:
                spans.append(((0,) if r[0] is None else (1, r[0]),
                              (1,) if r[1] is None else (0, r[1])))
        spans.sort(key=lambda s: s[0])
        self.los = [s[0] for s in spans]
        best, top = [], None
        for _lo, hi in spans:
            if top is None or hi > top:
                top = hi
            best.append(top)
        self.best = best      # largest end among spans starting at or before each

    def allows(self, v):
        i = bisect_right(self.los, (1, v))
        return i > 0 and self.best[i - 1] > (0, v)


class Solver:
    """Arc-consistent domains of one deployment for the plan as it stands."""

    def __init__(self, state, dep, build, requirers, deadline, shared):
        self.shared = shared           # (package, version run, units) -> values; one plan
        self.st = state
        self.run = dep.packages
        self.build = build
        self.fixed = build.assign.get(dep.id, {})
        self.requirers = requirers     # package -> packages with a release requiring it
        self.deadline = deadline
        self.dom = {}                  # package -> [_Val], arc consistent, by version
        self.comp_of = {}              # package -> its connected part (a set)
        self.memo = {}                 # (package, closing) -> (result, room it was asked for)
        self.nbr = {}                  # package -> set of linked packages it runs
        self.nodes = 0
        self.consistent = None
        self.covers = {}               # (x, y) -> (y's value list, its _Cover on x)
        self.forced = {}               # package -> (least moved cost, _excluded of moved)
        self.work_limit = None         # set while the budgeted arc-consistent search runs

    # ---- domains --------------------------------------------------------------
    def _values(self, x):
        st, run, build = self.st, self.run, self.build
        cur = run[x]
        if x in self.fixed:
            v = self.fixed[x]
            return [_Val(v, True, dict(st.requirements(x, v)), 0)]
        key = (x, len(build.units))
        every = self.shared.get(key)
        if every is None:
            every = self.shared[key] = self._every(x)
        out = [_Val(cur, False, dict(st.requirements(x, cur)), 0)]
        keys = run.keys()
        seen = set()
        for i in range(bisect_right(every[0], cur), len(every[0])):
            a = every[1][i]
            if a.sig not in seen and a.needs <= keys:
                seen.add(a.sig)
                out.append(a)
        return out

    def _every(self, x):
        """(versions, values) of every unyanked release of x, whatever a deployment runs."""
        st, build = self.st, self.build
        rel = st.releases.get(x, ())
        yanked = st.yanked.get(x, ())
        bounds = st.req_bounds.get(x, ())
        plain = x[0] == "plain"
        vers, vals = [], []
        for v in rel:
            if v in yanked:
                continue
            req = st.requirements(x, v)
            free = not plain and (x, v) in build.units
            a = _Val(v, True, dict(req), 0 if free else 1)
            a.sig = (req, bisect_right(bounds, v), free)
            vers.append(v)
            vals.append(a)
        return vers, vals

    def _component(self, pkg):
        """Packages linked to pkg by requirements of any of their values."""
        got = self.comp_of.get(pkg)
        if got is not None:
            return got
        comp = {pkg}
        todo = [pkg]
        while todo:
            x = todo.pop()
            vals = self.dom.get(x)
            if vals is None:
                vals = self.dom[x] = self._values(x)
            links = set(self.requirers.get(x, ()))
            for a in vals:
                links |= a.needs
            links &= self.run.keys()
            links.discard(x)
            self.nbr[x] = links
            for y in links:
                if y not in comp:
                    comp.add(y)
                    todo.append(y)
        for x in comp:      # links are symmetric
            for y in self.nbr[x]:
                self.nbr.setdefault(y, set()).add(x)
        for x in comp:
            self.comp_of[x] = comp
        return comp

    def _tick(self):
        self.nodes += 1
        if self.nodes & 63 == 0 and time.monotonic() > self.deadline:
            raise Exhausted()

    def _cover(self, x, y, dy):
        """The _Cover of y's values on x, kept while y's value list is the same object."""
        got = self.covers.get((x, y))
        if got is None or got[0] is not dy:
            got = self.covers[(x, y)] = (dy, _Cover(x, dy))
        return got[1]

    def _revise(self, dom, x, y):
        """Drop values of x with no compatible value of y; True when any was dropped."""
        dx, dy = dom[x], dom[y]
        self.nodes += len(dx) + 1
        if time.monotonic() > self.deadline:
            raise Exhausted()
        if self.work_limit is not None and self.nodes > self.work_limit:
            raise _Budget()
        stay_y = bool(dy) and not dy[0].moved
        vers = None
        cover = None
        keep = []
        for a in dx:
            moved = a.moved
            if not moved and stay_y:
                keep.append(a)          # both stay: nothing is checked
                continue
            # here a moves or every value of y moves, so a's requirement on y applies
            r = a.reqs.get(y)
            if r is None:
                # any value of y whose own requirement on x allows a
                if cover is None:
                    cover = self._cover(x, y, dy)
                if cover.allows(a.ver):
                    keep.append(a)
                continue
            if vers is None:
                vers = [b.ver for b in dy]
            lo = 0 if r[0] is None else bisect_left(vers, r[0])
            hi = len(dy) if r[1] is None else bisect_left(vers, r[1])
            v = a.ver
            for k in range(lo, hi):
                b = dy[k]       # a's requirement on y holds for b: check b's on x
                if not (moved or b.moved):
                    keep.append(a)
                    break
                rb = b.reqs.get(x)
                if rb is None or in_range(rb, v):
                    keep.append(a)
                    break
        if len(keep) == len(dx):
            return False
        dom[x] = keep
        return True

    def _propagate(self, dom, queue):
        """AC-3 from the arcs in queue; False when a domain becomes empty."""
        inq = set(queue)
        while queue:
            x, y = queue.pop()
            inq.discard((x, y))
            if x not in dom or y not in dom:
                continue
            if self._revise(dom, x, y):
                if not dom[x]:
                    return False
                for z in self.nbr[x]:
                    if z != y and z in dom and (z, x) not in inq:
                        inq.add((z, x))
                        queue.append((z, x))
        return True

    # ---- search ---------------------------------------------------------------
    def find(self, pkg, closing, room):
        """An allowed set {package: version} of new upgrades (packages not yet moved
        here) moving pkg to a version in `closing`, taking at most `room` slots; or None."""
        if pkg in self.fixed:
            return None
        mkey = (pkg, frozenset(closing))
        known = self.memo.get(mkey)
        if known is not None:
            got, asked = known
            if got is None and room <= asked:
                return None       # none within a larger room
            if got is not None and self._cost(got) <= room:
                return got
        got = self._find(pkg, closing, room)
        self.memo[mkey] = (got, room)
        return got

    def _cost(self, got):
        return self.build.cost(got)

    def _find(self, pkg, closing, room):
        comp = self._component(pkg)
        if self.consistent is None or not comp <= self.consistent:
            base = {x: self.dom[x] for x in comp}
            if not self._propagate(base, [(x, y) for x in comp for y in self.nbr[x]]):
                base = None
            for x in comp:
                self.dom[x] = base[x] if base else []
            self.consistent = (self.consistent or set()) | comp
        dom = {x: self.dom[x] for x in comp}
        # A class stands for all its versions in every check, but only some of them may
        # close the exposure: the target takes the first closing version of each class
        # that arc consistency kept.
        alive = {a.sig for a in dom[pkg] if a.moved}
        closing = set(closing)
        vers, vals = self.shared[(pkg, len(self.build.units))]
        target, seen = [], set()
        for i in range(bisect_right(vers, self.run[pkg]), len(vers)):
            a = vals[i]
            if a.sig in alive and a.sig not in seen and a.ver in closing:
                seen.add(a.sig)
                target.append(a)
        dom[pkg] = target
        if not target or self._least_cost(pkg, target) > room:
            return None
        if not self._propagate(dom, [(y, pkg) for y in self.nbr[pkg]]):
            return None
        # A short search that keeps arc consistency settles most questions; one it does
        # not settle within MAC_NODES goes to the conflict-learning search (cdcl.py).
        self.budget = MAC_NODES
        self.work_limit = self.nodes + MAC_WORK
        try:
            got = self._search(dom, room)
        except _Budget:
            now = time.monotonic()
            got = lsearch.search(dom, self.nbr, room,
                                 min(self.deadline, now + LS_SECONDS), LS_STEPS)
            if got is None:
                got = CDCL(dom, room, self.deadline).solve()
        finally:
            self.work_limit = None
        if got is None:
            return None
        if self._broken(got, dom) is not None or sum(a.cost for a in got.values()) > room:
            return None
        return {x: a.ver for x, a in got.items() if a.moved and x not in self.fixed}

    def _excluded(self, vals):
        """Packages every value in vals requires at a version other than the one run:
        if any of vals is taken, each of them has to move too."""
        run, out = self.run, None
        for a in vals:
            ex = {y for y, r in a.reqs.items() if y in run and not in_range(r, run[y])}
            out = ex if out is None else out & ex
            if not out:
                break
        return out or set()

    def _least_cost(self, pkg, target):
        """A lower bound on the slots of any allowed set moving pkg to a value of target:
        the packages that must move with it (by _excluded, transitively, over the
        arc-consistent domains), each at its cheapest moved value. Sound because a value
        removed by arc consistency is in no allowed set."""
        total = min(a.cost for a in target)
        seen, todo = {pkg}, list(self._excluded(target))
        while todo:
            y = todo.pop()
            if y in seen:
                continue
            seen.add(y)
            got = self.forced.get(y)
            if got is None:
                moved = [b for b in self.dom[y] if b.moved]
                got = self.forced[y] = ((min(b.cost for b in moved), self._excluded(moved))
                                        if moved else (float("inf"), set()))
            total += got[0]
            todo.extend(got[1])
        return total

    def _search(self, dom, room):
        self._tick()
        self.budget -= 1
        if self.budget < 0:
            raise _Budget()
        if sum(min(a.cost for a in vals) for vals in dom.values()) > room:
            return None
        pick = {x: (vals[0] if len(vals) == 1 or not vals[0].moved else None)
                for x, vals in dom.items()}
        broken = self._broken(pick, dom)
        if broken is None:
            if sum(a.cost for a in pick.values()) <= room:
                return pick
            broken = [x for x, vals in dom.items() if len(vals) > 1]
            if not broken:
                return None
        x = min(broken, key=lambda z: (len(dom[z]), z))
        order = sorted(dom[x], key=lambda a: (a.moved, a.cost, a.ver))
        for a in order:
            trial = dict(dom)
            trial[x] = [a]
            if self._propagate(trial, [(y, x) for y in self.nbr[x] if y in trial]):
                got = self._search(trial, room)
                if got is not None:
                    return got
        return None

    def _broken(self, pick, dom):
        """None when every package has a value in `pick` and they are pairwise
        compatible; else the packages with more than one value involved in a conflict."""
        bad = set()
        for x, a in pick.items():
            if a is None:
                bad.add(x)
                continue
            for y in self.nbr[x]:
                b = pick.get(y)
                if b is not None and y in dom and not _compatible(x, a, y, b):
                    bad.add(x)
                    bad.add(y)
        if not bad:
            return None
        open_ = [x for x in bad if len(dom[x]) > 1]
        return open_ or [x for x in dom if len(dom[x]) > 1]
