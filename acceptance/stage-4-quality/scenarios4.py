"""Stage-4 hand-built quarters whose best loss is worked out on paper, checked by exhaustive replay.

usage: scenarios4.py                 paper values vs stage-4 starting policy vs exhaustive best
       scenarios4.py --url URL       also play each against a revision; report its shortfall
       scenarios4.py --write DIR     write each quarter as DIR/<name>.json (inputs only)

Every package is plain (one upgrade, one slot, no requirements), so a day's plan is a choice of
which exposures to close. Each scenario isolates one stage-4 rule that changes what a choice
gains; V5 makes them compete for scarce slots. The play key of each quarter is searched so that
the simulator's draws are exactly the ones the paper names: no report is late, no upgrade fails
(except where named), and a team accepts exactly the named exposures. Weight = criticality x
severity x 10 if exploited x 5 if overdue (spec section 11); fix-by from the severity on the day
(stage 4 rule 5). "best" is the least loss over every sequence of plans the world accepts,
for a policy that knows only what the service was told by then (no draws, no future feed)."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "stage-3-quality"))
import offline4  # noqa: E402
from offline4 import world  # noqa: E402
from scenarios3 import ALL, quarter as quarter3  # noqa: E402

P, Q, R, S, T = "plain/libp", "plain/libq", "plain/libr", "plain/libs", "plain/libt"


def quarter(deps, advisories, days, slots, amend=(), flags=(), accept=(), fail=()):
    """deps [(id, crit, {key: version})]; advisories [(id, key, severity)] on day 0, each
    covering < 1.1.0 (1.1.0 released day 0 closes it). amend [(day, id, severity)];
    flags [(day, id, since)]; accept [(deployment, advisory, day)]: the team accepts exactly
    these; fail [(deployment, key, day)]: exactly these upgrades fail."""
    keys = sorted({k for _, _, p in deps for k in p})
    q = quarter3([(d, c, ALL, p) for d, c, p in deps], {k: [("1.1.0", 0, [])] for k in keys},
                 [(a, k, [(None, "1.1.0")], s) for a, k, s in advisories], days, slots)
    for day in q["days"]:
        day.update(amendments=[], withdrawals=[])
    for day, aid, sev in amend:
        q["days"][day]["amendments"].append({"advisory_id": aid, "day": day, "severity": sev})
    for day, aid, since in flags:
        q["days"][day]["exploited"].append({"advisory_id": aid, "since": since})
    # only draws that can matter: a report after the first plan day, an upgrade on a plan day,
    # an acceptance of a real low-severity pair from day 7 (open a week)
    low = [(d, a) for d, _, p in deps for a, k, s in advisories if s < 40 and k in p]
    plan_days = [n for n, sl in enumerate(slots if isinstance(slots, list) else [slots] * days)
                 if sl]
    want_acc, want_fail = set(accept), set(fail)
    for n in range(200000):
        key = hashlib.sha256(f"s4:{n}".encode()).digest()[:16]
        ok = all(world.draw(key, "late", d, day) >= world.LATE_SHARE
                 for d, _, _ in deps for day in range(plan_days[0] + 1, days))
        ok = ok and all((world.draw(key, "fail", d, k, day) < world.FAILED_SHARE) ==
                        ((d, k, day) in want_fail)
                        for d, _, p in deps for k in p for day in plan_days)
        ok = ok and all((world.draw(key, "accept", d, a, day) < world.ACCEPTED_SHARE) ==
                        ((d, a, day) in want_acc)
                        for d, a in low for day in range(7, days))
        if ok:
            q["play"] = key.hex()
            return q
    raise RuntimeError("no play key")


def scenarios():
    """name -> (quarter, rule it isolates)."""
    s = {}
    s["V1_accepted"] = (quarter(
        [("d01", 2, {P: "1.0.0"}), ("d02", 1, {Q: "1.0.0"})],
        [("A-L", P, 30), ("A-M", Q, 45)], 9, [0] * 8 + [1],
        accept=[("d01", "A-L", 7)]),
        "acceptance: the heavier exposure (2x30) is accepted on day 7; the one slot on day 8 "
        "gains only on the unaccepted one")
    s["V2_amended_fix_by"] = (quarter(
        [("d01", 1, {P: "1.0.0"}), ("d02", 1, {Q: "1.0.0"})],
        [("A-1", P, 92), ("A-2", Q, 80)], 10, [0] * 8 + [1, 1],
        amend=[(2, "A-1", 75)]),
        "rule 5: A-1 opened day 0 at 92 (fix-by day 7) is amended on day 2 to 75 (fix-by day "
        "30), so on day 8 it is not overdue and A-2 (80) weighs more")
    s["V3_late_flag"] = (quarter(
        [("d01", 1, {P: "1.0.0"}), ("d02", 1, {Q: "1.0.0"})],
        [("A-X", P, 40), ("A-Y", Q, 100)], 4, [0, 0, 1, 1],
        flags=[(2, "A-X", 0)]),
        "exploitation told late: the flag on day 2 (since day 0) makes A-X weigh 400 against "
        "A-Y's 100")
    s["V4_failed_upgrade"] = (quarter(
        [("d01", 1, {P: "1.0.0"}), ("d02", 1, {Q: "1.0.0"})],
        [("A-1", P, 50), ("A-2", Q, 40)], 3, [1, 1, 1],
        fail=[("d01", P, 0)]),
        "a failed upgrade: d01's upgrade on day 0 is not carried out; no scan follows (nothing "
        "changed), so the exposure is still open and must be planned again")
    s["V5_compete"] = (quarter(
        [("d01", 3, {P: "1.0.0"}), ("d02", 1, {Q: "1.0.0"}), ("d03", 1, {R: "1.0.0"}),
         ("d04", 2, {S: "1.0.0"}), ("d05", 1, {T: "1.0.0"})],
        [("A-L", P, 35), ("A-1", Q, 60), ("A-X", R, 15), ("A-Y", S, 50), ("A-2", T, 90)], 10,
        [0] * 7 + [1, 1, 1],
        amend=[(1, "A-1", 90)], flags=[(7, "A-X", 7)], accept=[("d01", "A-L", 7)]),
        "one slot a day on days 7-9 against: the heaviest exposure accepted on day 7, A-1 amended "
        "on day 1 to 90 so it is overdue from day 8 like A-2, A-X flagged on day 7 (15 -> 150), "
        "A-Y at 100 that never goes overdue in the quarter")
    return s


PAPER = {
    "V1_accepted": (780, 780, "days 0-6: 2x30 + 45 = 105, x7 = 735; day 7: A-L accepted (until 37): "
                    "45; day 8: close A-M: 0. Total 780. Spending day 8 on A-L: 45 more (825)."),
    "V2_amended_fix_by": (1349, 1349, "days 0-1: 92 + 80 = 172, x2 = 344; days 2-7: 75 + 80 = 155, "
                          "x6 = 930; day 8: close A-2, A-1 left: 75; day 9: close A-1: 0. Total "
                          "1349. Taking A-1 first (as if fix-by stayed day 7, 75x5 = 375): day 8 "
                          "leaves 80 (1354)."),
    "V3_late_flag": (1100, 1100, "loss counts exploitation from day 0: days 0-1: 40x10 + 100 = 500, "
                     "x2 = 1000; day 2: close A-X (400 > 100): 100; day 3: close A-Y: 0. Total 1100. "
                     "A-Y first on day 2 leaves 400 (1300)."),
    "V4_failed_upgrade": (130, 50, "start: day 0 close A-1 (50 > 40), it fails: 50 + 40 = 90; day 1 "
                          "A-1 again (no scan came, still open): 40; day 2 A-2: 0. Total 130. The "
                          "exhaustive best, 50, sees the draw (A-2 on day 0: 50, A-1 on day 1: 0); a "
                          "policy that cannot see it does no better than 130 here, so the paper "
                          "target for a revision is 130: plan A-1 again on day 1."),
    "V5_compete": (3700, 3460, "days 0: 3x35 + 60 + 90 + 15 + 2x50 = 370; days 1-6: A-1 at 90: 400 "
                   "x6 = 2400; common 2770. Day 7: A-L accepted (0). Told weights: A-X 150, A-Y 100, "
                   "A-1 90 and A-2 90 (both fix-by day 7, x5 from day 8). Start: day 7 A-X -> 90 + "
                   "90 + 100 = 280; day 8 A-1 (450) -> A-2 450 + A-Y 100 = 550; day 9 A-2 -> 100. "
                   "930 -> 3700. Best: day 7 A-1 -> 150 + 90 + 100 = 340; day 8 A-2 -> 250; day 9 "
                   "A-X -> 100. 690 -> 3460. Everything used is told by day 7: no hindsight."),
}


def best(q, slots_days):
    """Least loss over every sequence of plans: on each day with slots, close any one open
    exposure (or none); plans the world refuses are skipped."""
    deps = [d["deployment_id"] for d in q["reset"]["deployments"]]
    pkg = {d: next(iter(p)) for d, p in q["initial"].items()}
    out = None
    for seq in itertools.product([None, *deps], repeat=len(slots_days)):
        plans = {day: ([] if d is None else
                       [{"deployment_id": d, "ecosystem": "plain",
                         "package": pkg[d].split("/")[1], "version": "1.1.0"}])
                 for day, d in zip(slots_days, seq)}
        try:
            loss = offline4.play(q, lambda w, day, slots, plans=plans: plans.get(day, []))
        except Exception:  # pylint: disable=broad-exception-caught
            continue
        if out is None or loss < out[0]:
            out = (loss, seq)
    return out


def main():
    """Check the paper, then optionally measure a revision or write the inputs."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--write")
    ap.add_argument("--nocheck", action="store_true")
    args = ap.parse_args()
    for name, (q, rule) in scenarios().items():
        paper_start, paper_best, why = PAPER[name]
        start = offline4.start_loss(q)
        opt, seq = best(q, [n for n, d in enumerate(q["days"]) if d["slots"]])
        row = {"scenario": name, "rule": rule, "start": start, "best": opt, "best_plans": seq}
        if not args.nocheck:
            assert (start, opt) == (paper_start, paper_best), (row, why)
        if args.write:
            os.makedirs(args.write, exist_ok=True)
            with open(os.path.join(args.write, name + ".json"), "w", encoding="utf-8") as fh:
                json.dump(q, fh, indent=1)
        if args.url:
            service = world.Http(args.url)
            try:
                w = world.World(q, service, 4)
                w.play()
                world.audit(w)
                row["revision"] = w.result.loss
                row["short_of_best"] = w.result.loss - opt
            except Exception as error:  # pylint: disable=broad-exception-caught
                row["broke"] = f"{type(error).__name__}: {error}"[:300]
            service.close()
        row["paper"] = why
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
