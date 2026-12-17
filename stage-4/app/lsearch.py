"""A bounded local search tried before the conflict-learning search on a rule-4
completion question (KL1 of stage 3: planted instances whose answer the complete search
does not reach within the net).

Variables: the packages of one connected part, each with its arc-consistent values
(dom[x], the stay value first when there is one; the target's domain already cut to its
closing values). Start: every package at its stay value, the target at its cheapest
closing value. Step: take a package in a broken pair (two values of linked packages that
rule 3 forbids together) and give it the value with the fewest broken pairs, slots over
the room counting as broken pairs; ties and a little noise are random, with a fixed
seed (the same question gets the same answer). It stops at an assignment with no broken
pair within the room, or after `steps` steps, or at the deadline.

It can only answer "found": None says nothing, and the complete search runs next. The
caller re-checks every answer against rule 3 and the room (complete._find)."""
import random
import time

from .rule3 import in_range

NOISE = 0.1


def _ok(x, a, y, b):
    if not (a.moved or b.moved):
        return True
    r = a.reqs.get(y)
    if r is not None and not in_range(r, b.ver):
        return False
    r = b.reqs.get(x)
    return r is None or in_range(r, a.ver)


def search(dom, nbr, room, deadline, steps):
    pkgs = [x for x in dom]
    if any(not dom[x] for x in pkgs):
        return None
    rng = random.Random(len(pkgs) * 7919 + sum(len(dom[x]) for x in pkgs))
    pick = {}
    for x in pkgs:
        vals = dom[x]
        pick[x] = vals[0] if not vals[0].moved else min(vals, key=lambda a: a.cost)
    links = {x: [y for y in nbr.get(x, ()) if y in dom] for x in pkgs}
    open_ = [x for x in pkgs if len(dom[x]) > 1]
    if not open_:
        return None
    spent = sum(a.cost for a in pick.values())

    def broken_at(x):
        a = pick[x]
        return sum(1 for y in links[x] if not _ok(x, a, y, pick[y]))

    bad = {x for x in pkgs if broken_at(x)}
    for step in range(steps):
        if not bad and spent <= room:
            return dict(pick)
        if step & 15 == 0 and time.monotonic() > deadline:
            return None
        if bad:
            cand = [x for x in bad if len(dom[x]) > 1]
            if not cand:
                cand = [y for x in bad for y in links[x] if len(dom[y]) > 1]
                if not cand:
                    return None
        else:   # within no broken pair but over the room: move a costing package
            cand = [x for x in open_ if pick[x].cost > 0]
            if not cand:
                return None
        x = rng.choice(cand)
        old = pick[x]
        if rng.random() < NOISE:
            best = rng.choice(dom[x])
        else:
            best, score = None, None
            for a in dom[x]:
                br = sum(1 for y in links[x] if not _ok(x, a, y, pick[y]))
                over = max(0, spent - old.cost + a.cost - room)
                s = (br + 2 * over, rng.random())
                if score is None or s < score:
                    best, score = a, s
        if best is old:
            continue
        pick[x] = best
        spent += best.cost - old.cost
        for z in [x] + links[x]:
            if broken_at(z):
                bad.add(z)
            else:
                bad.discard(z)
    return None
