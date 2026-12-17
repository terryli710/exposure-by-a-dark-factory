"""Stage-2 hand-built quarters whose best loss is worked out on paper, checked by exhaustive search.

usage: scenarios2.py                 paper values vs stage-2 starting policy vs exhaustive best
       scenarios2.py --url URL       also play each against a revision; report its shortfall
       scenarios2.py --write DIR     write each quarter as DIR/<name>.json (inputs only)

Each scenario isolates one stage-2 rule that changes what a choice costs or gains (shared slots,
plain against shared, yanks, freezes, an ecosystem's order); T6 makes them compete for scarce
slots. The paper arithmetic is in PAPER and is asserted. Weight = criticality x severity here
(no exploitation, nothing overdue within these few days)."""
from __future__ import annotations

import argparse
import itertools
import json
import os

import offline2
from offline2 import world

TOK = {"feed_token": "feedtok1", "scanner_token": "scantok1", "ops_token": "opstok1"}
ALL = list(range(7))


def quarter(deps, releases, advisories, days, slots, yanks=None, freezes=None):
    """deps: [(id, crit, windows, {eco/pkg: version})]; releases {eco/pkg: [(version, day)]};
    advisories [(id, eco/pkg, [(introduced, fixed)], severity)] on day 0;
    yanks {day: [(eco/pkg, version)]}; freezes {day: [(deployment, from, until)]} by team t01."""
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

    released = {(k, v) for k, vs in releases.items() for v, _ in vs}
    for _, _, _, p in deps:                      # a scan names released versions only (spec §8)
        for key, v in p.items():
            if (key, v) not in released:
                released.add((key, v))
                q["days"][0]["releases"].append({**named(key), "version": v, "day": 0})
    for key, versions in releases.items():
        for v, day in versions:
            q["days"][day]["releases"].append({**named(key), "version": v, "day": day})
    for aid, key, ranges, sev in advisories:
        q["days"][0]["advisories"].append(
            {"advisory_id": aid, **named(key), "severity": sev, "likelihood": 1, "day": 0,
             "ranges": [{"introduced": i, "fixed": f} for i, f in ranges]})
    for day, rows in (yanks or {}).items():
        q["days"][day]["yanks"] += [{**named(k), "version": v, "day": day} for k, v in rows]
    for day, rows in (freezes or {}).items():
        q["days"][day]["freezes"] += [{"deployment_id": d, "from": f, "until": u, "by": "t01"}
                                      for d, f, u in rows]
    return q


def scenarios():
    """name -> (quarter, rule it isolates)."""
    s = {}
    h = "heron/libh"
    s["T1_shared_version"] = (quarter(
        [("d01", 1, ALL, {h: "1.0"}), ("d02", 1, ALL, {h: "1.1"}), ("d03", 1, ALL, {h: "1.1"})],
        {h: [("1.1", 0), ("1.2", 0)]},
        [("A-1", h, [("1.0", "1.1")], 60), ("A-2", h, [("1.1", "1.2")], 50)], 2, 1),
        "shared slot: one heron version for all three deployments costs one slot")
    s["T2_plain_vs_shared"] = (quarter(
        [("d01", 1, ALL, {"plain/libp": "1.0.0"}), ("d02", 1, ALL, {"plain/libp": "1.0.0"}),
         ("d03", 1, ALL, {h: "1.0"}), ("d04", 1, ALL, {h: "1.0"})],
        {"plain/libp": [("1.1.0", 0)], h: [("1.1", 0)]},
        [("A-P", "plain/libp", [(None, "1.1.0")], 60), ("A-H", h, [(None, "1.1")], 50)], 2, 2),
        "a plain upgrade takes its own slot; two heron upgrades to one version take one")
    s["T3_yank"] = (quarter(
        [("d01", 1, ALL, {h: "1.0"}), ("d02", 1, ALL, {h: "1.1"})],
        {h: [("1.1", 0), ("1.2", 0), ("1.3", 3)]},
        [("A-1", h, [("1.0", "1.1")], 60), ("A-2", h, [("1.1", "1.2")], 50)], 4, 1,
        yanks={1: [(h, "1.2.0")]}),
        "yank: the shared closing release is yanked on day 1; the next comes on day 3")
    s["T4_freeze"] = (quarter(
        [("d01", 1, ALL, {"plain/libp": "1.0.0"}), ("d02", 1, ALL, {"plain/libq": "1.0.0"})],
        {"plain/libp": [("1.1.0", 0)], "plain/libq": [("1.1.0", 0)]},
        [("A-1", "plain/libp", [(None, "1.1.0")], 50), ("A-2", "plain/libq", [(None, "1.1.0")], 60)],
        5, 1, freezes={0: [("d01", 1, 3)]}),
        "freeze: d01 is frozen on days 1-3, announced on day 0")
    c = "crane/libc"
    s["T5_crane_order"] = (quarter(
        [("d01", 1, ALL, {c: "1.0-1"})],
        {c: [("1.1~rc1-1", 0), ("1.1-1", 0)]},
        [("A-1", c, [(None, "1.1~rc1-1")], 40), ("A-2", c, [(None, "1.1-1")], 30)], 2, 1),
        "crane order: 1.1~rc1-1 is older than 1.1-1 and closes only one of two advisories")
    s["T6_compete"] = (quarter(
        [("d01", 5, [0], {"plain/libp": "1.0.0"}),
         ("d02", 1, ALL, {h: "1.0"}), ("d03", 1, ALL, {h: "1.0"}),
         ("d04", 2, ALL, {c: "1.0-1"})],
        {"plain/libp": [("1.1.0", 0)], h: [("1.1", 0), ("1.2", 0), ("1.3", 3)],
         c: [("1.1~rc1-1", 0), ("1.1-1", 0)]},
        [("A-P", "plain/libp", [(None, "1.1.0")], 40), ("A-H", h, [(None, "1.2")], 30),
         ("A-C1", c, [(None, "1.1~rc1-1")], 45), ("A-C2", c, [(None, "1.1-1")], 45)],
        4, [2, 1, 1, 1], yanks={1: [(h, "1.2")]}, freezes={0: [("d04", 1, 3)]}),
        "windows, criticality, a shared heron slot, a yank, a freeze and crane order compete "
        "for 2+1+1+1 slots")
    return s


# (starting policy loss, best loss) with the arithmetic
PAPER = {
    "T1_shared_version": (150, 0, "start: d0 d01 A-1 (60) -> oldest closer 1.1 (1 slot, full); d01 now "
                          "in A-2; d02/d03 need 1.2, a new slot: passed. d0 loss d01 50 + d02 50 + d03 50 "
                          "= 150; d1 all three -> 1.2 in one slot: 0. Best: d0 all three -> 1.2 (closes "
                          "A-1 and A-2), one slot: 0."),
    "T2_plain_vs_shared": (100, 60, "start: d0 d01, d02 plain (60 each) take both slots; heron passed: "
                           "50+50 = 100; d1 heron pair in one slot: 0. Best: d0 heron pair (1 slot) + d01 "
                           "(1 slot): d02 60; d1 d02: 0 -> 60."),
    "T3_yank": (300, 0, "start: d0 d01 -> 1.1 (oldest closer of A-1) lands in A-2; d02 needs 1.2, no slot. "
                "d0 50+50; d1, d2 1.2 yanked, nothing closes A-2: 100 each; d3 1.3 released, both "
                "-> 1.3 in one slot: 0 -> 300. Best: d0 both -> 1.2 in one slot: 0."),
    "T4_freeze": (200, 60, "start: d0 d02 (60) first; d01 (50) open d0 and frozen d1-d3: 50 x 4 = 200; "
                  "d4 d01: 0. Best: d0 d01, d1 d02: 60."),
    "T5_crane_order": (30, 0, "start: d0 A-1 (40) -> oldest closer 1.1~rc1-1; A-2 (30) stays; d1 -> 1.1-1: "
                       "30. Best: d0 -> 1.1-1 closes both: 0."),
    "T6_compete": (540, 180, "start: d0 A-P (crit 5: 200) slot 1; A-C1 (crit 2: 90) -> 1.1~rc1-1 slot 2; "
                   "heron pair needs a new slot: passed. d0 A-C2 90 + heron 60 = 150; d1, d2 1.2 yanked, "
                   "d04 frozen: 150 each; d3 1.3 released, heron pair -> 1.3 (1 slot), d04 still frozen: "
                   "90 -> 540. Best: d0 A-P + d04 -> 1.1-1 (closes both): heron 60 on d0, d1, d2; d3 heron "
                   "-> 1.3: 0 -> 180."),
}


def best(q):
    """Exhaustive best loss (with the plans) under rules 3 and 4 as stage 2 counts slots, knowing
    the future: releases and yanks by day, freezes, windows."""
    reset, days = q["reset"], q["days"]
    deps = {d["deployment_id"]: d for d in reset["deployments"]}
    advs = [dict(a, key=f"{a['ecosystem']}/{a['package']}") for a in days[0]["advisories"]]
    sev = {a["advisory_id"]: a["severity"] for a in advs}
    frozen = {}
    for day in days:
        for f in day["freezes"]:
            frozen.setdefault(f["deployment_id"], []).append((f["from"], f["until"]))

    def eco(key):
        return key.split("/")[0]

    def order(key, v):
        return world.order(eco(key), v)

    def targets(day, key):
        rel = [r["version"] for n in range(day + 1) for r in days[n]["releases"]
               if f"{r['ecosystem']}/{r['package']}" == key]
        gone = [order(key, y["version"]) for n in range(day + 1) for y in days[n]["yanks"]
                if f"{y['ecosystem']}/{y['package']}" == key]
        return [v for v in rel if order(key, v) not in gone]

    def held(run):
        return {(d, a["advisory_id"]) for (d, k), v in run
                for a in advs if a["key"] == k and world.inside(eco(k), v, a["ranges"])}

    def open_today(day, d):
        return day % 7 in deps[d]["windows"] and not any(f <= day <= u for f, u in frozen.get(d, ()))

    def cost(ups):
        return len({(k, order(k, v)) for (_, k), v in ups if eco(k) != "plain"}) + \
            sum(eco(k) == "plain" for (_, k), _ in ups)

    memo = {}

    def go(day, run, began):
        if day == len(days):
            return 0, []
        state = (day, run, tuple(sorted(began.items())))
        if state in memo:
            return memo[state]
        slots, out, now = days[day]["slots"], None, held(run)
        opts = [((d, k), [x for x in targets(day, k) if order(k, x) > order(k, v)])
                for (d, k), v in run if open_today(day, d)]
        for choice in itertools.product(*[[None] + vs for _, vs in opts]):
            ups = [(pair, c) for (pair, _), c in zip(opts, choice) if c is not None]
            taken = cost(ups)
            if taken > slots:
                continue
            if taken < slots and any(
                    c is None and any((pair[0], a["advisory_id"]) in now and a["key"] == pair[1] and
                                      any(not world.inside(eco(pair[1]), x, a["ranges"]) for x in vs)
                                      for a in advs)
                    for (pair, vs), c in zip(opts, choice)):
                continue        # rule 4
            nrun = dict(run)
            nrun.update(ups)
            h = held(nrun.items())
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
    args = ap.parse_args()
    for name, (q, rule) in scenarios().items():
        paper_start, paper_best, why = PAPER[name]
        start = offline2.start_loss(q)
        opt, plans = best(q)
        replay = offline2.play(q, lambda w, day, slots, plans=plans: plans[day])
        row = {"scenario": name, "rule": rule, "start": start, "best": opt, "best_replayed": replay}
        assert (start, opt, replay) == (paper_start, paper_best, paper_best), (row, why)
        if args.write:
            os.makedirs(args.write, exist_ok=True)
            with open(os.path.join(args.write, name + ".json"), "w", encoding="utf-8") as fh:
                json.dump(q, fh, indent=1)
        if args.url:
            service = world.Http(args.url)
            try:
                w = world.World(q, service, 2)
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
