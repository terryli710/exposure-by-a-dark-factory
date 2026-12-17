"""Offline play of a quarter with no service: the simulator's World, its requests answered by a
null service whose plans come from a planner function. The world still holds each plan to
rules 3 and 4 and counts the loss from the truth, exactly as when it plays a real service.

Used for start_loss (the spec §14 starting policy) and for exhaustive best plans on tiny
hand-built quarters. Not a service and not part of any sealed suite."""
from __future__ import annotations

import os
import sys

SIM = os.environ.get("SIM_DIR", "/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/"
                                "challenges/exposure/test")
sys.path.insert(0, SIM)
import world_1 as world  # noqa: E402  pylint: disable=wrong-import-position


class NullService:
    """Answers every POST with the status the world expects; plans come from `planner(w, day,
    slots)`. GETs are never needed because `compare` is switched off."""

    def __init__(self, planner):
        self.planner, self.w, self.calls, self.slowest = planner, None, 0, 0.0

    def reset(self, body):  # noqa: D401
        """Nothing to reset."""

    def close(self):
        """Nothing to close."""

    def post(self, path, token, body, key):  # pylint: disable=unused-argument
        """The status the world expects; a plan from the planner."""
        if path == "/plans":
            ups = self.planner(self.w, body["day"], body["slots"])
            return 201, {"plan": {"day": body["day"], "slots": body["slots"], "upgrades": ups}}
        if path in ("/releases", "/advisories"):
            return 201, {}
        return 200, {}


class OfflineWorld(world.World):
    """The simulator with the service's account taken on trust."""

    def compare(self):
        """No service to compare."""


def play(quarter, planner) -> int:
    """The loss of `quarter` when `planner` makes every plan."""
    service = NullService(planner)
    w = OfflineWorld(quarter, service, 1)
    service.w = w
    w.play()
    return w.result.loss


def start_policy(w, day, slots):
    """Spec §14, word for word, from what the service has been told."""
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
        ranked.append((-wt, d, a, e["package"], min(closers, key=world.version)))
    ups, done = [], set()
    for _, d, _, p, v in sorted(ranked):
        if len(ups) >= slots:
            break
        if (d, p) in done:
            continue
        done.add((d, p))
        ups.append({"deployment_id": d, "package": p, "version": v})
    return ups


def start_loss(quarter) -> int:
    """The loss of the starting policy on `quarter`."""
    return play(quarter, start_policy)
