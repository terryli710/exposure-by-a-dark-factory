"""The exact search for one rule-4 completion question, by a compiled SAT solver
(Glucose 4 through python-sat, installed when the image is built). Stage-4 fix of KL1:
the earlier pure-Python searches (a learning search and a local search) did not reach the
answer of planted instances within the net; this encoding, solved by a compiled solver,
does (DECISIONS.md D4.8, the csp4 grid in NOTES.md).

Input, as complete.py builds it: the arc-consistent domains of one connected part of a
deployment (`dom[x]`, in version order: the stay value first when x has one; the
target package's domain already cut to its closing values) and the room in slots.

Order encoding. For each package x with values 0..n-1:
  - g(x, k) for k = 1..n-1 means "x is at value k or later" (g(x, k) implies g(x, k-1));
  - value i holds exactly when g(x, i) and not g(x, i+1), so x has exactly one value.
A requirement of value a on package y, a range of y's versions, is an interval [lo, hi)
of y's values (they are in version order), so "a implies y inside it" is two short
clauses: a -> g(y, lo) and a -> not g(y, hi). When a stays and so can y, both staying
is never checked (rule 3 checks requirements of and on upgraded packages only): a then
implies "y stays or y is in [lo, hi)". These clauses, with the same from y's side,
forbid exactly the pairs rule 3 forbids.
Room: m(x) is implied by every value of x that costs a slot; at most `room` of the m(x)
are true (sequential counter).

`solve` returns {package: value}, or None when a solver proved that none exists, and
raises rule3.Exhausted when the deadline stops every run first. Runs: the question as it
comes (Glucose 4, FIRST_SECONDS), then short runs (SLICE_SECONDS) on copies with variables
renamed and clauses reordered at random, Glucose 4 and MapleLCMDistChronoBT side by side;
any run's answer is exact, so the first one counts. The caller re-checks
every answer against rule 3 and the room."""
import random
import threading
import time
from bisect import bisect_left

from pysat.card import CardEnc, EncType
from pysat.solvers import Solver

from .rule3 import Exhausted

SOLVERS = ("g4", "mcb")     # Glucose 4, then MapleLCMDistChronoBT for the restarts
FIRST_SECONDS = 0.15        # the run on the question as it comes
SLICE_SECONDS = 0.1         # each later run, on a shuffled copy


class _Encoding:
    def __init__(self, dom, room):
        self.dom = dom
        self.clauses = []
        self.value_of = {}          # variable -> (package, value)
        self.top = 0
        self.vals = {}              # package -> its value variables
        self.ge = {}                # package -> [None, g(x, 1), ..., g(x, n-1)]
        for x in dom:
            self._package(x)
        vers = {x: [a.ver for a in dom[x]] for x in dom}
        for x in dom:
            for v, a in zip(self.vals[x], dom[x]):
                for y, r in a.reqs.items():
                    if y in dom:
                        self._requirement(v, a, y, r, vers[y])
        self._room(room)

    def _new(self):
        self.top += 1
        return self.top

    def _package(self, x):
        n = len(self.dom[x])
        vs = [self._new() for _ in range(n)]
        g = [None] + [self._new() for _ in range(1, n)]
        self.vals[x], self.ge[x] = vs, g
        add = self.clauses.append
        for k in range(2, n):
            add([-g[k], g[k - 1]])
        for i, v in enumerate(vs):
            self.value_of[v] = (x, self.dom[x][i])
            back = [v]
            if i >= 1:
                add([-v, g[i]])
                back.append(-g[i])
            if i + 1 < n:
                add([-v, -g[i + 1]])
                back.append(g[i + 1])
            add(back)

    def _at_least(self, y, k):
        """The literal "y is at value k or later", or True / False."""
        if k <= 0:
            return True
        if k >= len(self.dom[y]):
            return False
        return self.ge[y][k]

    def _requirement(self, v, a, y, r, vy):
        lo = 0 if r[0] is None else bisect_left(vy, r[0])
        hi = len(vy) if r[1] is None else bisect_left(vy, r[1])
        add = self.clauses.append
        g_lo, g_hi = self._at_least(y, lo), self._at_least(y, hi)
        if not a.moved and not self.dom[y][0].moved:      # y may stay with a
            if hi == 0:
                g_1 = self._at_least(y, 1)
                if g_1 is not False:
                    add([-v, -g_1])                       # a -> y stays
                return
            if lo > 0 and g_lo is not True:               # a -> y stays or y >= lo
                g_1 = self._at_least(y, 1)
                add([-v] + ([] if g_1 is False else [-g_1])
                    + ([] if g_lo is False else [g_lo]))
        elif g_lo is not True:                            # a -> y >= lo
            add([-v] + ([] if g_lo is False else [g_lo]))
        if g_hi is True:                                  # no value of y is below hi
            add([-v])
        elif g_hi is not False:                           # a -> y < hi
            add([-v, -g_hi])

    def _room(self, room):
        costing = []
        for x in self.dom:
            paid = [v for v, a in zip(self.vals[x], self.dom[x]) if a.cost >= 1]
            if paid:
                m = self._new()
                costing.append(m)
                self.clauses.extend([-v, m] for v in paid)
        if len(costing) <= room:
            return
        if room <= 0:
            self.clauses.extend([-m] for m in costing)
            return
        card = CardEnc.atmost(lits=costing, bound=room, top_id=self.top,
                              encoding=EncType.seqcounter)
        self.top = max(self.top, card.nv)
        self.clauses.extend(card.clauses)


def solve(dom, room, deadline):
    if room < 0 or any(not dom[x] for x in dom):
        return None
    enc = _Encoding(dom, room)
    if time.monotonic() >= deadline:
        raise Exhausted()
    # The order the question comes in settles most questions in milliseconds; the rest
    # have heavy-tailed solve times (DECISIONS.md D4.8), so short runs on shuffled copies,
    # two solvers side by side (each releases the GIL while it searches), follow until
    # one answers or the net comes.
    model = _run(SOLVERS[0], enc.clauses, min(deadline, time.monotonic() + FIRST_SECONDS))
    if model is None:
        model = _restarts(enc, deadline)
    if model is False:
        return None
    out = {}
    for lit in model:
        got = enc.value_of.get(lit)
        if got is not None:
            out[got[0]] = got[1]
    return out


def _run(name, clauses, until, live=None, lock=None):
    """One solver run until `until`: the model, False (none exists) or None (stopped)."""
    left = until - time.monotonic()
    if left <= 0:
        return None
    with Solver(name=name, bootstrap_with=clauses) as s:
        if live is not None:
            with lock:
                if live.get("done"):
                    return None
                live[id(s)] = s
        timer = threading.Timer(left, s.interrupt)
        timer.start()
        try:
            ok = s.solve_limited(expect_interrupt=True)
        finally:
            timer.cancel()
            if live is not None:
                with lock:
                    live.pop(id(s), None)
        if ok is None:
            return None
        return s.get_model() if ok else False


def _shuffled(enc, seed):
    """The same clauses with variables renamed and clauses reordered by `seed`; and the
    map back from new variable to old."""
    rnd = random.Random(seed)
    perm = list(range(1, enc.top + 1))
    rnd.shuffle(perm)
    back = [0] * (enc.top + 1)
    for old, new in enumerate(perm, 1):
        back[new] = old
    cl = [[perm[l - 1] if l > 0 else -perm[-l - 1] for l in c] for c in enc.clauses]
    rnd.shuffle(cl)
    return cl, back


def _restarts(enc, deadline):
    live, lock, answer = {}, threading.Lock(), []

    def worker(k, name):
        seed = k + 1
        # a copy costs tens of milliseconds of Python: none is begun near the net
        while deadline - time.monotonic() > SLICE_SECONDS / 2:
            with lock:
                if live.get("done"):
                    return
            cl, back = _shuffled(enc, seed)
            seed += len(SOLVERS)
            got = _run(name, cl, min(deadline, time.monotonic() + SLICE_SECONDS), live, lock)
            if got is None:
                continue
            with lock:
                if not live.get("done"):
                    live["done"] = True
                    answer.append(False if got is False else
                                  [back[l] if l > 0 else -back[-l] for l in got])
                    for key, other in list(live.items()):
                        if key != "done":
                            other.interrupt()
            return

    threads = [threading.Thread(target=worker, args=(k, n), daemon=True)
               for k, n in enumerate(SOLVERS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if not answer:
        raise Exhausted()
    return answer[0]
