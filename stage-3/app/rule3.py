"""Rule 3 with requirements (stage 3 "Plans", rulings P2 and P3), per deployment.

An assignment maps packages of one deployment to the versions the plan moves them
to (the plan's upgrades of that deployment, `fixed`, plus a candidate set). It is
allowed when, after the upgrades are carried out together:
- every requirement of an upgraded package names a package the deployment runs,
  whose version after the plan is inside the requirement's range;
- every requirement on an upgraded package, of any package the deployment runs
  (at its version after the plan), holds;
- the plan's upgrades take at most `slots` slots (shared non-plain slots).

`DepSearch.find` looks for a set S of upgrades of packages the plan does not
upgrade yet on that deployment, with `fixed` + S allowed, that includes a given
target upgrade. It is a depth-first search that starts from the target and only
adds upgrades a violated requirement forces:
- an upgraded X requires Y, and Y's version after the plan is outside the range:
  Y must move (if Y is already moved, this branch is dead);
- a package X that stays requires an upgraded U, and U's new version is outside
  the range: X must move.
Every allowed set containing the target contains the upgrades this forcing finds
on the path that follows it, so the search is complete (DECISIONS.md, "Rule 4").
Versions of one package that behave alike for every check (same requirements,
between the same bounds of every range any release requires of the package, same
slot cost) are tried once: one can replace the other in any allowed set.
Phases 1-2 of the plan use it with node limits and stop (Exhausted) at
Build.deadline. Rule 4's completion uses it only for 16 nodes a pair, then the exact
search of complete.py (DECISIONS.md "Rule 4 completion").
"""
import time
from bisect import bisect_left, bisect_right


class Exhausted(Exception):
    """The search used up its node budget."""


DEAD = object()


def in_range(rng, v):
    intro, fixed = rng
    return (intro is None or v >= intro) and (fixed is None or v < fixed)


class Build:
    """A plan being built: upgrades per deployment and the slots they take."""

    def __init__(self, state, slots):
        self.state = state
        self.slots = slots
        self.assign = {}     # dep_id -> {package: version key}
        self.units = set()   # (package, version) of non-plain upgrades in the plan
        self.used = 0
        self.nodes = 0
        self.limit = float("inf")      # nodes allowed for the current call
        self.deadline = float("inf")   # time.monotonic() at which every search stops

    def taken(self, dep_id, pkg):
        return pkg in self.assign.get(dep_id, ())

    def cost(self, members):
        """Slots that adding these upgrades {package: version} would take."""
        extra = 0
        new_units = set()
        for pkg, ver in members.items():
            if pkg[0] == "plain":
                extra += 1
            elif (pkg, ver) not in self.units and (pkg, ver) not in new_units:
                new_units.add((pkg, ver))
                extra += 1
        return extra

    def add(self, dep_id, members):
        self.used += self.cost(members)
        for pkg, ver in members.items():
            if pkg[0] != "plain":
                self.units.add((pkg, ver))
        self.assign.setdefault(dep_id, {}).update(members)

    def upgrades(self):
        out = []
        for dep_id in sorted(self.assign):
            for pkg, ver in sorted(self.assign[dep_id].items()):
                out.append((dep_id, pkg, ver))
        return out


class DepSearch:
    def __init__(self, state, dep, build):
        self.st = state
        self.run = dep.packages
        self.build = build
        self.fixed = build.assign.get(dep.id, {})
        incoming = {}   # package -> [(package that stays and requires it, range)]
        for x, vx in self.run.items():
            for y, rng in state.requirements(x, vx):
                incoming.setdefault(y, []).append((x, rng))
        self.incoming = incoming

    # ---- checks ----------------------------------------------------------------
    def violation(self, a):
        """None when the assignment is allowed by the requirement checks; DEAD when
        no larger assignment can be; else (package that must move, range or None)."""
        reqs = self.st.requirements
        run = self.run
        for x, vx in a.items():
            for y, rng in reqs(x, vx):
                vy = a.get(y)
                if vy is None:
                    cur = run.get(y)
                    if cur is None:
                        return DEAD          # requires a package the deployment does not run
                    if not in_range(rng, cur):
                        return (y, rng)
                elif not in_range(rng, vy):
                    return DEAD
        for u, vu in a.items():
            for x, rng in self.incoming.get(u, ()):
                if x not in a and not in_range(rng, vu):
                    return (x, None)
        return None

    def _new_cost(self, a):
        return self.build.cost({p: v for p, v in a.items() if p not in self.fixed})

    # ---- search ----------------------------------------------------------------
    def find(self, pkg, versions, max_cost):
        """The first allowed set {package: version} (new upgrades only) that moves
        pkg to one of `versions` (tried in order) and takes at most max_cost slots."""
        a = dict(self.fixed)
        for ver in versions:
            a[pkg] = ver
            got = self._dfs(a, max_cost)
            del a[pkg]
            if got is not None:
                return got
        return None

    def _dfs(self, a, max_cost):
        build = self.build
        build.nodes += 1
        if build.nodes > build.limit or (
                build.nodes & 31 == 0 and time.monotonic() > build.deadline):
            raise Exhausted()
        if self._new_cost(a) > max_cost:
            return None
        viol = self.violation(a)
        if viol is None:
            return {p: v for p, v in a.items() if p not in self.fixed}
        if viol is DEAD:
            return None
        y, rng = viol
        for v in self.distinct(y, self._choices(y, rng, a), a):
            a[y] = v
            got = self._dfs(a, max_cost)
            del a[y]
            if got is not None:
                return got
        return None

    def _choices(self, y, rng, a):
        """Released, unyanked versions of y newer than the one run (inside rng), oldest
        first, that every requirement of an upgraded package on y allows and whose own
        requirements on packages already placed hold."""
        st = self.st
        rel = st.releases.get(y, ())
        lo = bisect_right(rel, self.run[y])
        hi = len(rel)
        if rng is not None:
            if rng[0] is not None:
                lo = max(lo, bisect_left(rel, rng[0]))
            if rng[1] is not None:
                hi = min(hi, bisect_left(rel, rng[1]))
        on_y = [r for x, vx in a.items() for q, r in st.requirements(x, vx) if q == y]
        yanked = st.yanked.get(y, ())
        for i in range(lo, hi):
            v = rel[i]
            if v in yanked or not all(in_range(r, v) for r in on_y):
                continue
            ok = True
            for z, r in st.requirements(y, v):
                vz = a.get(z, self.run.get(z))
                if vz is None or (z in a and not in_range(r, vz)):
                    ok = False
                    break
            if ok:
                yield v

    def distinct(self, y, versions, a):
        """One version per class that the checks cannot tell apart (the first of each
        class in the given order)."""
        seen = set()
        bounds = self.st.req_bounds.get(y, ())
        plain = y[0] == "plain"
        units = self.build.units
        for v in versions:
            zero = not plain and (y, v) in units      # joins a slot the plan already takes
            sig = (self.st.requirements(y, v), bisect_right(bounds, v), zero)
            if sig not in seen:
                seen.add(sig)
                yield v
