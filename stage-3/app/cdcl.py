"""Conflict-driven search with clause learning for one rule-4 completion question (fix
G1 on 14ac806; DECISIONS.md "Rule 4 completion").

Input: the arc-consistent domains of one connected part of a deployment (complete.py),
the target package's domain already cut to its closing values, and the room. One
boolean variable per value ("package x is at this value"). Constraints:
  - exactly one value per package: an at-least-one clause, and at-most-one kept
    natively (a value made true makes every other value of its package false);
  - rule 3, pair by pair: a value v and a value u of another package conflict when
    not both stay and one's requirement on the other's package excludes the other's
    version. Kept natively: when v becomes true, every value in conflict with v
    becomes false, with the two-literal clause (not v or not u) as the reason;
  - room: a package costs 1 slot when its true value costs 1, or while it has no true
    value but its stay value is false (or it has none) and every value it has left
    costs 1. When the costs exceed the room, the clause that forbids the literals
    that caused them is the conflict.
  - support clauses: a value that requires y implies one of y's values in its range
    (or y's stay value when this one stays), which with at-most-one implies the conflicts.
Search: first-UIP learning with backjumping; decisions on packages that must move first
(most conflict activity per open value; last moved value, else least forcing), else a
free package stays; Luby restarts with randomised ties. It is complete: it answers None
only when no assignment satisfies every constraint. The caller re-checks the answer.
"""
import random
import time
from bisect import bisect_right

from .rule3 import Exhausted

RESTART_BASE = 64
USE_CONFLICTS = False   # the support clauses imply them (with at-most-one)


def _luby(i):
    k = 1
    while (1 << k) - 1 < i:
        k += 1
    while (1 << k) - 1 != i:
        i -= (1 << (k - 1)) - 1
        k = 1
        while (1 << k) - 1 < i:
            k += 1
    return 1 << (k - 1)


class CDCL:
    def __init__(self, dom, room, deadline):
        self.deadline = deadline
        self.room = room
        self.pkgs = list(dom)
        var_pkg, var_val, pkg_vars, stay, mincost1 = [], [], [], [], []
        self.ids = {}
        for pi, x in enumerate(self.pkgs):
            ids = []
            for a in dom[x]:
                ids.append(len(var_val))
                var_pkg.append(pi)
                var_val.append(a)
            self.ids[x] = ids
            pkg_vars.append(ids)
            s = ids[0] if ids and not dom[x][0].moved else None
            stay.append(s)
            mincost1.append(all(var_val[v].cost >= 1 for v in ids if v != s))
        self.var_pkg, self.var_val, self.pkg_vars = var_pkg, var_val, pkg_vars
        self.stay, self.mincost1 = stay, mincost1
        self.stay_ids = {s for s in stay if s is not None}
        self.vers = {x: [a.ver for a in dom[x]] for x in self.pkgs}
        # requirements on each package, by bound, for the reverse half of the conflicts
        on = {x: ([], []) for x in self.pkgs}
        for v, a in enumerate(var_val):
            for y, r in a.reqs.items():
                got = on.get(y)
                if got is None:
                    continue
                if r[0] is not None:
                    got[0].append((r[0], v))
                if r[1] is not None:
                    got[1].append((r[1], v))
        self.on = {}
        for x, (los, his) in on.items():
            los.sort()
            his.sort()
            self.on[x] = ([k for k, _ in los], [v for _, v in los],
                          [k for k, _ in his], [v for _, v in his])
        n = len(var_val)
        self.n = n
        self.val = [-1] * n
        self.level = [0] * n
        self.reason = [None] * n
        self.act = [0.0] * n
        self.last = [None] * len(stay)  # package -> moved value it last held
        self.conf = [None] * n
        self.force = [None] * n
        self.watches = [[] for _ in range(2 * n)]
        self.trail = []
        self.lim = []
        self.qhead = 0
        self.truev = [None] * len(self.pkgs)
        self.costing = [0] * len(self.pkgs)
        self.spent = 0
        self.inc = 1.0
        self.pact = [0.0] * len(self.pkgs)
        self.rng = random.Random(len(self.pkgs) * 7919 + n)   # same question, same run
        self.units = []
        for pi, ids in enumerate(pkg_vars):
            clause = [2 * v for v in ids]
            if len(clause) == 1:
                self.units.append(clause)
            elif clause:
                self.watches[clause[0]].append(clause)
                self.watches[clause[1]].append(clause)
            self._recost(pi)
        # support clauses: a value that requires y implies one of y's values its range
        # allows (and y's stay value when this value stays: both staying is not checked)
        for v, a in enumerate(var_val):
            for y, r in a.reqs.items():
                ids = self.ids.get(y)
                if ids is None:
                    continue
                vers = self.vers[y]
                lo = 0 if r[0] is None else self._first_at_or_after(vers, r[0])
                hi = len(vers) if r[1] is None else self._first_at_or_after(vers, r[1])
                sup = ids[lo:hi]
                if not a.moved and lo > 0 and stay[self.pkgs.index(y)] == ids[0]:
                    sup = [ids[0]] + sup
                if len(sup) == len(ids):
                    continue
                clause = [2 * v + 1] + [2 * b for b in sup]
                if len(clause) == 1:
                    self.units.append(clause)
                else:
                    self.watches[clause[0]].append(clause)
                    self.watches[clause[1]].append(clause)

    # ---- conflicts of one value ---------------------------------------------------
    def _conflicts(self, v):
        if not USE_CONFLICTS:
            return ()
        got = self.conf[v]
        if got is not None:
            return got
        a = self.var_val[v]
        x = self.pkgs[self.var_pkg[v]]
        out = []
        for y, r in a.reqs.items():
            ids = self.ids.get(y)
            if ids is None:
                continue
            vers = self.vers[y]
            lo = 0 if r[0] is None else self._first_at_or_after(vers, r[0])
            hi = len(vers) if r[1] is None else self._first_at_or_after(vers, r[1])
            out.extend(ids[:lo])
            out.extend(ids[hi:])
        lo_keys, lo_ids, hi_keys, hi_ids = self.on[x]
        out.extend(lo_ids[bisect_right(lo_keys, a.ver):])   # requires at least more than a
        out.extend(hi_ids[:bisect_right(hi_keys, a.ver)])   # requires below a or at most a
        if not a.moved:
            stays = self.stay_ids
            out = [u for u in out if u not in stays]
        self.conf[v] = out
        return out

    @staticmethod
    def _first_at_or_after(vers, k):
        lo, hi = 0, len(vers)
        while lo < hi:
            mid = (lo + hi) // 2
            if vers[mid] < k:
                lo = mid + 1
            else:
                hi = mid
        return lo

    # ---- assignment ---------------------------------------------------------------
    def _recost(self, pi):
        tv = self.truev[pi]
        if tv is not None:
            c = 1 if self.var_val[tv].cost >= 1 else 0
        else:
            s = self.stay[pi]
            c = 1 if self.mincost1[pi] and (s is None or self.val[s] == 0) else 0
        if c != self.costing[pi]:
            self.spent += c - self.costing[pi]
            self.costing[pi] = c
            return c
        return 0

    def _cost_clause(self):
        out = []
        for pi, c in enumerate(self.costing):
            if not c:
                continue
            tv = self.truev[pi]
            if tv is not None and self.var_val[tv].cost >= 1:
                out.append(2 * tv + 1)
            elif self.stay[pi] is not None:
                out.append(2 * self.stay[pi])
        return out

    def _enqueue(self, lit, reason):
        v = lit >> 1
        self.val[v] = 1 - (lit & 1)
        self.level[v] = len(self.lim)
        self.reason[v] = reason
        self.trail.append(lit)

    def _propagate(self):
        val, trail, watches = self.val, self.trail, self.watches
        while self.qhead < len(trail):
            p = trail[self.qhead]
            self.qhead += 1
            v = p >> 1
            pi = self.var_pkg[v]
            if not p & 1:
                self.truev[pi] = v
                nv = 2 * v + 1
                for o in self.pkg_vars[pi]:
                    if o != v:
                        s = val[o]
                        if s == 1:
                            return [2 * o + 1, nv]
                        if s == -1:
                            self._enqueue(2 * o + 1, [2 * o + 1, nv])
                for o in self._conflicts(v):
                    s = val[o]
                    if s == 1:
                        return [2 * o + 1, nv]
                    if s == -1:
                        self._enqueue(2 * o + 1, [2 * o + 1, nv])
            if self._recost(pi) and self.spent > self.room:
                return self._cost_clause()
            false = p ^ 1
            ws = watches[false]
            watches[false] = keep = []
            i, n = 0, len(ws)
            while i < n:
                c = ws[i]
                i += 1
                if c[0] == false:
                    c[0], c[1] = c[1], false
                first = c[0]
                s = val[first >> 1]
                if s != -1 and s == 1 - (first & 1):
                    keep.append(c)
                    continue
                for k in range(2, len(c)):
                    q = c[k]
                    sq = val[q >> 1]
                    if sq == -1 or sq == 1 - (q & 1):
                        c[1], c[k] = q, false
                        watches[q].append(c)
                        break
                else:
                    keep.append(c)
                    if s != -1:          # first is false too
                        keep.extend(ws[i:])
                        return c
                    self._enqueue(first, c)
        return None

    def _cancel(self, level):
        if len(self.lim) <= level:
            return
        stop = self.lim[level]
        val, trail = self.val, self.trail
        for k in range(len(trail) - 1, stop - 1, -1):
            v = trail[k] >> 1
            pi = self.var_pkg[v]
            if self.truev[pi] == v:
                self.truev[pi] = None
                if v != self.stay[pi]:
                    self.last[pi] = v
            val[v] = -1
            self.reason[v] = None
            self._recost(pi)
        del trail[stop:]
        del self.lim[level:]
        self.qhead = len(trail)

    def _bump(self, v):
        self.act[v] += self.inc
        self.pact[self.var_pkg[v]] += self.inc
        if self.act[v] > 1e100:
            self.act = [a * 1e-100 for a in self.act]
            self.inc *= 1e-100
            self.pact = [a * 1e-100 for a in self.pact]

    def _analyze(self, confl):
        level, seen = self.level, set()
        dl = len(self.lim)
        learnt = [None]
        count = 0
        p = None
        idx = len(self.trail) - 1
        clause = confl
        while True:
            for q in (clause if p is None else clause[1:]):
                v = q >> 1
                if v not in seen and level[v] > 0:
                    seen.add(v)
                    self._bump(v)
                    if level[v] == dl:
                        count += 1
                    else:
                        learnt.append(q)
            while (self.trail[idx] >> 1) not in seen:
                idx -= 1
            p = self.trail[idx]
            idx -= 1
            v = p >> 1
            seen.discard(v)
            count -= 1
            if count <= 0:
                break
            clause = self.reason[v]
        learnt[0] = p ^ 1
        back = 0
        if len(learnt) > 1:
            k = max(range(1, len(learnt)), key=lambda j: level[learnt[j] >> 1])
            learnt[1], learnt[k] = learnt[k], learnt[1]
            back = level[learnt[1] >> 1]
        self.inc /= 0.95
        return learnt, back

    def _forces(self, v):
        """Packages (indices) whose stay value cannot hold with value v: v requires them
        outside the version they run, or their stay value requires v's package outside
        v's version."""
        got = self.force[v]
        if got is None:
            a = self.var_val[v]
            got = []
            if a.moved:
                for y, r in a.reqs.items():
                    ids = self.ids.get(y)
                    if ids is not None and self.stay[self.var_pkg[ids[0]]] is not None:
                        if not (r[0] is None or self.var_val[ids[0]].ver >= r[0]) or not (
                                r[1] is None or self.var_val[ids[0]].ver < r[1]):
                            got.append(self.var_pkg[ids[0]])
                x = self.pkgs[self.var_pkg[v]]
                lo_keys, lo_ids, hi_keys, hi_ids = self.on[x]
                for u in lo_ids[bisect_right(lo_keys, a.ver):] + hi_ids[:bisect_right(hi_keys, a.ver)]:
                    if u in self.stay_ids:
                        got.append(self.var_pkg[u])
            self.force[v] = got
        return got

    def _decide(self):
        """A value to make true. Packages that must move (stay value false, or none)
        come first: the one with the most conflict activity per open value; its value is
        the one it last held if still open, else the open value that forces the fewest
        packages still free to stay. When no package must move, the next package with
        an open stay value stays."""
        val, truev, act, stay = self.val, self.truev, self.pact, self.stay
        best, best_score, keep = None, -1.0, None
        for pi, ids in enumerate(self.pkg_vars):
            if truev[pi] is not None:
                continue
            s = stay[pi]
            if s is not None and val[s] != 0:
                if keep is None and val[s] == -1:
                    keep = s
                continue
            free = 0
            for v in ids:
                if val[v] == -1:
                    free += 1
            if not free:
                continue
            score = (act[pi] + 1.0) / free * (1.0 + 0.3 * self.rng.random())
            if score > best_score:
                best, best_score = pi, score
        if best is None:
            return keep
        last = self.last[best]
        if last is not None and val[last] == -1:
            return last

        rnd = self.rng.random

        def forcing(v):
            n = 0
            for y in self._forces(v):
                sy = stay[y]
                if truev[y] is None and sy is not None and val[sy] != 0:
                    n += 1
            return (n, -self.act[v], rnd())
        return min((v for v in self.pkg_vars[best] if val[v] == -1), key=forcing)

    def solve(self):
        """{package: _Val} satisfying every constraint, or None; Exhausted at the deadline."""
        for c in self.units:
            if self.val[c[0] >> 1] == -1:
                self._enqueue(c[0], c)
            elif self.val[c[0] >> 1] == 0:
                return None
        if self.spent > self.room:
            return None
        conflicts, restart, luby_i = 0, RESTART_BASE, 1
        while True:
            confl = self._propagate()
            if confl is not None:
                conflicts += 1
                if time.monotonic() > self.deadline:
                    raise Exhausted()
                dl = max((self.level[q >> 1] for q in confl), default=0)
                if dl == 0:
                    return None
                if dl < len(self.lim):
                    self._cancel(dl)
                learnt, back = self._analyze(confl)
                self._cancel(back)
                if len(learnt) == 1:
                    self._enqueue(learnt[0], learnt)
                else:
                    self.watches[learnt[0]].append(learnt)
                    self.watches[learnt[1]].append(learnt)
                    self._enqueue(learnt[0], learnt)
                if conflicts >= restart:
                    luby_i += 1
                    restart = conflicts + RESTART_BASE * _luby(luby_i)
                    self._cancel(0)
                    self.last = [None] * len(self.last)
                continue
            v = self._decide()
            if v is None:
                return {self.pkgs[pi]: self.var_val[tv] for pi, tv in enumerate(self.truev)}
            self.lim.append(len(self.trail))
            self._enqueue(2 * v, None)
