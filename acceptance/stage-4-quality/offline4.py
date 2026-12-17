"""Offline play of a stage-4 quarter with no service: world_3's World, its requests answered by a
null service whose plans come from a planner function. The world still holds each plan to rules
3 and 4 as stage 3 states them, and counts the loss from the truth, as with a real service.

start_policy is spec stage 4, "A starting policy" (stage 3's, with every open exposure accepted on
the plan's day left off the list); stage 3's is: §14 as amended by stages 2 and 3, with the
P10 tie-break for sets (fewest extra slots, then the upgrades sorting first by (package, version
order)). It is the stand-in for start_loss: the planning replaced and nothing else, since the
world takes the service's other answers on trust here. Not a service, not in any sealed suite.

Readings (ASSUMPTION, measurement only):
- "When a walk adds an upgrade, walk the list again": a walk goes to the end of the list and is
  then repeated; it does not restart at the first addition.
- A set's search uses world_3.World.closing's mending moves (move the required package into the
  range, or the requiring package to any newer release, each package once). Every allowed set is
  reached by such moves, so the shallowest level holds every set with the fewest upgrades."""
from __future__ import annotations

import os
import sys

SIM = os.environ.get("SIM_DIR", "/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/"
                                "challenges/exposure/test")
sys.path.insert(0, SIM)
import world_4 as world  # noqa: E402  pylint: disable=wrong-import-position

STATUS = {"/releases": 201, "/advisories": 201, "/freezes": 201, "/acceptances": 201}


class NullService:
    """Answers every POST with the status the world expects; plans come from `planner(w, day,
    slots)`. GETs are never needed because `compare` is switched off."""

    def __init__(self, planner):
        self.planner, self.w, self.calls, self.slowest = planner, None, 0, 0.0

    def reset(self, body):
        """Nothing to reset."""

    def close(self):
        """Nothing to close."""

    def post(self, path, token, body, key):  # pylint: disable=unused-argument
        """The status the world expects; a plan from the planner."""
        if path == "/plans":
            ups = self.planner(self.w, body["day"], body["slots"])
            return 201, {"plan": {"day": body["day"], "slots": body["slots"], "upgrades": ups}}
        return STATUS.get(path, 200), {}


class OfflineWorld(world.World):
    """The simulator with the service's account taken on trust."""

    def compare(self):
        """No service to compare."""


def play(quarter, planner) -> int:
    """The loss of `quarter` when `planner` makes every plan."""
    service = NullService(planner)
    w = OfflineWorld(quarter, service, 4)
    service.w = w
    w.play()
    return w.result.loss


def _ranked(w, day):
    """§14's list: open exposures on deployments in window and not frozen today that some
    released, unyanked version newer than the one run would close; by weight today, highest
    first, then deployment_id, then advisory_id. Closers oldest first."""
    ranked = []
    for d, a, e in w.pairs():
        if not w.windowed(d):
            continue
        if w.until(d, a, day) is not None:      # stage 4: accepted on the plan's day, left off
            continue
        closers = w.closers(a, e)
        if not closers:
            continue
        adv = w.advisories[a]
        due = world.fix_by(e["opened_day"], adv["severity"])
        wt = world.weight(w.criticality(d, day), adv["severity"], adv["exploited_day"], day, due)
        key = e["package"]
        eco = key.split("/")[0]
        closers.sort(key=lambda v, eco=eco: world.order(eco, v))
        ranked.append((-wt, d, a, key, closers))
    ranked.sort(key=lambda r: r[:3])
    return ranked


def _up(w, d, key, v):
    return {"deployment_id": d, **w.named(key), "version": v}


def fewest_set(w, ups, slots, done, d, targets, key):
    """Every allowed set of upgrades of d moving key to one of targets, with the fewest
    upgrades; the P10 choice among them; or None."""
    running = w.reported[d] or {}

    def newer(package):
        return [v for v in w.targets(package)
                if (d, package) not in done and package in running
                and w.older(package, running[package], v)]

    level = {frozenset({(key, v)}) for v in targets}
    while level:
        found, nxt = [], set()
        for chosen in level:
            extra = [_up(w, d, k, v) for k, v in sorted(chosen)]
            if w.cost(ups + extra) > slots:
                continue
            problem = w.broken(d, ups + extra)
            if problem is None:
                found.append(extra)
                continue
            holder, _, dep, wanted, _ = problem
            names = {k for k, _ in chosen}
            for v in newer(dep):
                if dep not in names and world.holds(dep.split("/")[0], v, wanted):
                    nxt.add(chosen | {(dep, v)})
            for v in newer(holder):
                if holder not in names:
                    nxt.add(chosen | {(holder, v)})
        if found:
            def rank(extra):
                cost = w.cost(ups + extra) - w.cost(ups)
                order = sorted((w.key_of(u), world.order(u["ecosystem"], u["version"]))
                               for u in extra)
                return cost, order
            return min(found, key=rank)
        level = nxt
    return None


def start_policy(w, day, slots):
    """Spec stage 3, "A starting policy" (see the module text)."""
    ranked = _ranked(w, day)
    ups, done = [], set()
    while True:
        added = False
        for _, d, _, key, closers in ranked:
            if (d, key) in done:
                continue
            for v in closers:
                trial = ups + [_up(w, d, key, v)]
                if w.cost(trial) <= slots and w.broken(d, trial) is None:
                    ups, added = trial, True
                    done.add((d, key))
                    break
        if added:
            continue
        for _, d, _, key, closers in ranked:
            if (d, key) in done:
                continue
            got = fewest_set(w, ups, slots, done, d, closers, key)
            if got is not None:
                ups = ups + got
                for u in got:
                    done.add((d, w.key_of(u)))
                break
        else:
            return ups


def start_loss(quarter) -> int:
    """The loss of the starting policy on `quarter`."""
    return play(quarter, start_policy)


if __name__ == "__main__":
    import json
    import time
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    profile = sys.argv[2] if len(sys.argv) > 2 else "standard"
    sizes = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    t0 = time.monotonic()
    q = world.make_quarter(seed, profile=profile, **sizes)
    t1 = time.monotonic()
    print(json.dumps({"seed": seed, "profile": profile, "sizes": sizes, "start_loss": start_loss(q),
                      "make_s": round(t1 - t0, 1), "play_s": round(time.monotonic() - t1, 1)}))
