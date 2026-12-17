"""Offline play of a stage-2 quarter with no service: world_2's World, its requests answered by a
null service whose plans come from a planner function. The world still holds each plan to rules
3 and 4 (slots counted as in "Plans") and counts the loss from the truth, as with a real service.

Used for stage-2 start_loss (spec stage 2, "A starting policy") and for exhaustive best plans on
tiny hand-built quarters. Not a service and not part of any sealed suite."""
from __future__ import annotations

import os
import sys

SIM = os.environ.get("SIM_DIR", "/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/"
                                "challenges/exposure/test")
sys.path.insert(0, SIM)
import world_2 as world  # noqa: E402  pylint: disable=wrong-import-position

STATUS = {"/releases": 201, "/advisories": 201, "/freezes": 201}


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
    w = OfflineWorld(quarter, service, 2)
    service.w = w
    w.play()
    return w.result.loss


def start_policy(w, day, slots):
    """Spec stage 2, "A starting policy", word for word, from what the service has been told:
    §14's ranked list (windows and no freeze on the day, some non-yanked released version newer
    than the running one closes it), walked to the end; each exposure whose (deployment, package)
    has no upgrade yet gets the oldest closing version that keeps the plan within `slots` slots
    (a non-plain upgrade to a version already in the plan for that package joins its slot)."""
    ranked = []
    for d, a, e in w.pairs():
        if not w.windowed(d):
            continue
        closers = w.closers(a, e)
        if not closers:
            continue
        adv = w.advisories[a]
        due = world.fix_by(e["opened_day"], adv["severity"])
        wt = world.weight(w.criticality(d, day), adv["severity"], adv["exploited_day"], day, due)
        eco = e["package"].split("/")[0]
        closers.sort(key=lambda v, eco=eco: world.order(eco, v))
        ranked.append((-wt, d, a, e["package"], closers))
    ups, done, groups, taken = [], set(), set(), 0
    for _, d, _, key, closers in sorted(ranked, key=lambda r: r[:3]):
        if (d, key) in done:
            continue
        eco = key.split("/")[0]
        for v in closers:
            group = (key, world.order(eco, v))
            extra = 1 if eco == "plain" or group not in groups else 0
            if taken + extra <= slots:
                break
        else:
            continue
        taken += extra
        if eco != "plain":
            groups.add(group)
        done.add((d, key))
        ups.append({"deployment_id": d, **w.named(key), "version": v})
    return ups


def start_loss(quarter) -> int:
    """The loss of the starting policy on `quarter`."""
    return play(quarter, start_policy)


if __name__ == "__main__":
    import json
    import time
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    sizes = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    t0 = time.monotonic()
    q = world.make_quarter(seed, **sizes)
    t1 = time.monotonic()
    print(json.dumps({"seed": seed, "sizes": sizes, "start_loss": start_loss(q),
                      "make_s": round(t1 - t0, 1), "play_s": round(time.monotonic() - t1, 1)}))
