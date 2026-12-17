"""Stage-3 hand-built quarters whose best loss is worked out on paper, checked by exhaustive search.

usage: scenarios3.py                 paper values vs stage-3 starting policy vs exhaustive best
       scenarios3.py --url URL       also play each against a revision; report its shortfall
       scenarios3.py --write DIR     write each quarter as DIR/<name>.json (inputs only)

Each scenario isolates one stage-3 rule that changes what a choice costs or gains: a requirement
that makes a fix a set of several upgrades (several slots), a requirement that makes the oldest
allowed closer the cheap but short one, a set shared by several deployments (non-plain upgrades
to one version share a slot). U4 makes them compete for scarce slots. The paper arithmetic is in
PAPER and is asserted. Weight = criticality x severity (no exploitation, nothing overdue)."""
from __future__ import annotations

import argparse
import itertools
import json
import os

import offline3
from offline3 import world

TOK = {"feed_token": "feedtok1", "scanner_token": "scantok1", "ops_token": "opstok1"}
ALL = list(range(7))


def quarter(deps, releases, advisories, days, slots):
    """deps: [(id, crit, windows, {eco/pkg: version})]; releases {eco/pkg: [(version, day,
    [(eco/pkg required, introduced, fixed)])]}; advisories [(id, eco/pkg, [(introduced, fixed)],
    severity)] on day 0."""
    slots = slots if isinstance(slots, list) else [slots] * days
    q = {"reset": {"teams": [{"team_id": "t01", "token": "teamtok1"}],
                   "deployments": [{"deployment_id": d, "team_id": "t01", "criticality": c,
                                    "windows": w} for d, c, w, _ in deps], **TOK},
         "initial": {d: dict(p) for d, _, _, p in deps},
         "days": [{"day": n, "releases": [], "advisories": [], "exploited": [], "deploys": [],
                   "changes": [], "tokens": [], "slots": slots[n], "yanks": [], "freezes": []}
                  for n in range(days)]}

    def named(key):
        eco, pkg = key.split("/")
        return {"ecosystem": eco, "package": pkg}

    released = {(k, v) for k, vs in releases.items() for v, _, _ in vs}
    for _, _, _, p in deps:                      # a scan names released versions only
        for key, v in p.items():
            if (key, v) not in released:
                released.add((key, v))
                q["days"][0]["releases"].append({**named(key), "version": v, "day": 0,
                                                 "requires": []})
    for key, versions in releases.items():
        for v, day, reqs in versions:
            q["days"][day]["releases"].append(
                {**named(key), "version": v, "day": day,
                 "requires": [{"package": r.split("/")[1], "range": {"introduced": i, "fixed": f}}
                              for r, i, f in reqs]})
    for aid, key, ranges, sev in advisories:
        q["days"][0]["advisories"].append(
            {"advisory_id": aid, **named(key), "severity": sev, "likelihood": 1, "day": 0,
             "ranges": [{"introduced": i, "fixed": f} for i, f in ranges]})
    return q


Z, A, P, Q = "wren/libz", "wren/api", "plain/libp", "plain/libq"
W, K = "wren/libw", "wren/worker"


def zapi(day=0):
    """libz 1.1.0; api 1.0.0 requires libz < 1.1.0, api 2.0.0 requires libz >= 1.1.0."""
    return {Z: [("1.1.0", day, [])],
            A: [("1.0.0", 0, [(Z, None, "1.1.0")]), ("2.0.0", day, [(Z, "1.1.0", None)])]}


def wwork():
    """libw 1.1.0, 2.0.0; worker 1.0.0 requires libw < 2.0.0, worker 2.0.0 requires >= 2.0.0."""
    return {W: [("1.1.0", 0, []), ("2.0.0", 0, [])],
            K: [("1.0.0", 0, [(W, None, "2.0.0")]), ("2.0.0", 0, [(W, "2.0.0", None)])]}


def scenarios():
    """name -> (quarter, rule it isolates)."""
    s = {}
    za = {Z: "1.0.0", A: "1.0.0"}
    s["U1_set_vs_singles"] = (quarter(
        [("d01", 2, ALL, za), ("d02", 1, ALL, {P: "1.0.0"}), ("d03", 1, ALL, {Q: "1.0.0"})],
        {**zapi(), P: [("1.1.0", 0, [])], Q: [("1.1.0", 0, [])]},
        [("A-Z", Z, [(None, "1.1.0")], 60), ("A-P", P, [(None, "1.1.0")], 50),
         ("A-Q", Q, [(None, "1.1.0")], 50)], 2, 2),
        "requirements: the heaviest exposure needs a set of two upgrades (two slots); the walk "
        "takes two single upgrades first")
    s["U2_newer_set_closes_both"] = (quarter(
        [("d01", 1, ALL, {W: "1.0.0", K: "1.0.0"})], wwork(),
        [("A-1", W, [(None, "1.1.0")], 60), ("A-2", W, [("1.1.0", "2.0.0")], 50)], 2, 2),
        "requirements: the oldest closer rule 3 allows (libw 1.1.0, one slot) lands in A-2; the "
        "set libw 2.0.0 + worker 2.0.0 closes both")
    s["U3_shared_set"] = (quarter(
        [("d01", 1, ALL, za), ("d02", 1, ALL, za), ("d03", 1, ALL, za),
         ("d04", 1, ALL, {P: "1.0.0"}), ("d05", 1, ALL, {Q: "1.0.0"})],
        {**zapi(), P: [("1.1.0", 0, [])], Q: [("1.1.0", 0, [])]},
        [("A-Z", Z, [(None, "1.1.0")], 80), ("A-P", P, [(None, "1.1.0")], 100),
         ("A-Q", Q, [(None, "1.1.0")], 90)], 2, 2),
        "shared slots: one set (libz 1.1.0 + api 2.0.0) on three deployments takes two slots "
        "together and closes more than the two heavier plain exposures")
    s["U4_compete"] = (quarter(
        [("d01", 2, ALL, za), ("d02", 1, ALL, za), ("d03", 1, ALL, za),
         ("d04", 1, ALL, {P: "1.0.0"}), ("d05", 1, ALL, {W: "1.0.0", K: "1.0.0"})],
        {**zapi(), P: [("1.1.0", 0, [])], **wwork()},
        [("A-Z", Z, [(None, "1.1.0")], 50), ("A-P", P, [(None, "1.1.0")], 90),
         ("A-W1", W, [(None, "1.1.0")], 40), ("A-W2", W, [("1.1.0", "2.0.0")], 35)],
        3, [2, 1, 2]),
        "a shared two-slot set, a plain single, and a single that lands in a second advisory "
        "against a two-slot set compete for 2+1+2 slots")
    return s


# (starting policy loss, best loss) with the arithmetic
PAPER = {
    "U1_set_vs_singles": (120, 100, "start: d0 list A-Z d01 (2x60=120), A-P d02 (50), A-Q d03 (50). Walk: "
                          "libz 1.1.0 alone breaks api 1.0.0 (< 1.1.0): passed; d02, d03 plain: both slots. "
                          "Set step: d01's set needs 2 more slots: none. d0 loss 120; d1 the set: 0 -> 120. "
                          "Best: d0 the set libz 1.1.0 + api 2.0.0 (2 slots): 50+50; d1 both plains: 0 -> 100."),
    "U2_newer_set_closes_both": (50, 0, "start: d0 walk: A-1 (60) oldest closer rule 3 allows is libw 1.1.0 "
                                 "(worker 1.0.0 wants < 2.0.0: holds), 1 slot; d01 now in A-2 (50); libw "
                                 "already moved in this plan: nothing more. d0 50; d1 set libw 2.0.0 + worker "
                                 "2.0.0: 0 -> 50. Best: d0 that set (2 slots) closes A-1 and A-2: 0."),
    "U3_shared_set": (240, 190, "start: d0 list A-P d04 (100), A-Q d05 (90), A-Z d01..d03 (80 each). Walk: "
                      "both plains (2 slots); libz alone breaks api: passed. d0 loss 3x80 = 240; d1 set for "
                      "d01 (2 slots), d02 and d03 the same versions (0 extra): 0 -> 240. Best: d0 the shared "
                      "set on d01..d03 (2 slots): 100+90; d1 both plains: 0 -> 190."),
    "U4_compete": (505, 170, "start: d0 (2 slots) list A-Z d01 (100), A-P d04 (90), A-Z d02, d03 (50), A-W1 "
                   "d05 (40). Walk: libz alone breaks api; d04 plain (slot 1); d05 libw 1.1.0 (slot 2) lands "
                   "in A-W2. d0 loss 100+50+50+35 = 235. d1 (1 slot): every set needs 2: 235. d2 (2 slots): "
                   "set on d01, same on d02, d03 (2 slots); d05 needs libw 2.0.0 + worker 2.0.0, 2 more: 35 "
                   "-> 505. Best: d0 shared set on d01..d03: 90 (d04) + 40 (d05) = 130; d1 d04 plain: 40; "
                   "d2 d05 set libw 2.0.0 + worker 2.0.0: 0 -> 170."),
}


def best(q):  # pylint: disable=too-many-locals,too-many-statements
    """Exhaustive best loss (with the plans) under rules 3 and 4 as stage 3 states them,
    knowing the future: releases by day and windows (no yanks or freezes here)."""
    reset, days = q["reset"], q["days"]
    deps = {d["deployment_id"]: d for d in reset["deployments"]}
    advs = [dict(a, key=f"{a['ecosystem']}/{a['package']}") for a in days[0]["advisories"]]
    sev = {a["advisory_id"]: a["severity"] for a in advs}

    def eco(key):
        return key.split("/")[0]

    def order(key, v):
        return world.order(eco(key), v)

    needs = {}
    for n, day in enumerate(days):
        for r in day["releases"]:
            key = f"{r['ecosystem']}/{r['package']}"
            needs[(key, order(key, r["version"]))] = (n, [(f"{r['ecosystem']}/{x['package']}", x["range"])
                                                          for x in r["requires"]])

    def targets(day, key):
        return sorted({r["version"] for m in range(day + 1) for r in days[m]["releases"]
                       if f"{r['ecosystem']}/{r['package']}" == key}, key=lambda v: order(key, v))

    def held(run):
        return {(d, a["advisory_id"]) for (d, k), v in run
                for a in advs if a["key"] == k and world.inside(eco(k), v, a["ranges"])}

    def rule3(run, d, moved):
        """After d's upgrades `moved`, every requirement of or on a moved package holds."""
        running = {k: v for (dd, k), v in run.items() if dd == d}
        for k, v in running.items():
            for dep, wanted in needs[(k, order(k, v))][1]:
                if (k in moved or dep in moved) and not world.holds(eco(dep), running.get(dep), wanted):
                    return False
        return True

    def cost(ups):
        return len({(k, order(k, v)) for (_, k), v in ups if eco(k) != "plain"}) + \
            sum(eco(k) == "plain" for (_, k), _ in ups)

    def allowed(run, ups):
        nrun = dict(run)
        nrun.update(ups)
        return all(rule3(nrun, d, {k for (dd, k), _ in ups if dd == d})
                   for d in {d for (d, _), _ in ups}), nrun

    memo = {}

    def go(day, run, began):  # pylint: disable=too-many-locals
        if day == len(days):
            return 0, []
        state = (day, run, tuple(sorted(began.items())))
        if state in memo:
            return memo[state]
        slots, out = days[day]["slots"], None
        rund = dict(run)
        opts = [((d, k), [x for x in targets(day, k) if order(k, x) > order(k, v)])
                for (d, k), v in run if day % 7 in deps[d]["windows"]]
        for choice in itertools.product(*[[None] + vs for _, vs in opts]):
            ups = [(pair, c) for (pair, _), c in zip(opts, choice) if c is not None]
            taken = cost(ups)
            if taken > slots:
                continue
            ok, nrun = allowed(rund, ups)
            if not ok:
                continue
            h = held(nrun.items())
            if taken < slots:           # rule 4: no allowed set of one deployment closes more
                moved = {pair for pair, _ in ups}
                violated = False
                for d in deps:
                    free = [(pair, vs) for pair, vs in opts if pair[0] == d and pair not in moved]
                    for extra in itertools.product(*[[None] + vs for _, vs in free]):
                        add = [(pair, c) for (pair, _), c in zip(free, extra) if c is not None]
                        if not add or cost(ups + add) > slots:
                            continue
                        ok2, nrun2 = allowed(rund, ups + add)
                        if ok2 and any(x not in held(nrun2.items()) for x in h if x[0] == d):
                            violated = True
                            break
                    if violated:
                        break
                if violated:
                    continue
            nb = {pa: began.get(pa, day) for pa in h}
            loss = sum(world.weight(deps[d]["criticality"], sev[a], None, day,
                                    world.fix_by(nb[(d, a)], sev[a])) for d, a in h)
            rest, plans = go(day + 1, tuple(sorted(nrun.items())), nb)
            if out is None or loss + rest < out[0]:
                out = (loss + rest, [[{"deployment_id": pr[0], "ecosystem": eco(pr[1]),
                                       "package": pr[1].split("/")[1], "version": v}
                                      for pr, v in ups]] + plans)
        memo[state] = out
        return out

    run0 = {(d, k): v for d, pk in q["initial"].items() for k, v in pk.items()}
    return go(0, tuple(sorted(run0.items())), {})


def main():
    """Check the paper, then optionally measure a revision or write the inputs."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--write")
    ap.add_argument("--nocheck", action="store_true")
    args = ap.parse_args()
    for name, (q, rule) in scenarios().items():
        paper_start, paper_best, why = PAPER[name]
        start = offline3.start_loss(q)
        opt, plans = best(q)
        replay = offline3.play(q, lambda w, day, slots, plans=plans: plans[day])
        row = {"scenario": name, "rule": rule, "start": start, "best": opt, "best_replayed": replay}
        if not args.nocheck:
            assert (start, opt, replay) == (paper_start, paper_best, paper_best), (row, why)
        if args.write:
            os.makedirs(args.write, exist_ok=True)
            with open(os.path.join(args.write, name + ".json"), "w", encoding="utf-8") as fh:
                json.dump(q, fh, indent=1)
        if args.url:
            service = world.Http(args.url)
            try:
                w = world.World(q, service, 3)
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
