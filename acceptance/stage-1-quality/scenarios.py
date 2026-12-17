"""Hand-built quarters whose best loss is worked out on paper, checked by exhaustive search.

usage: scenarios.py                 paper values vs §14 policy vs exhaustive best (no service)
       scenarios.py --url URL       also play each against a revision; report its shortfall

Each scenario isolates one rule that changes what a choice costs or gains; S7 makes several
compete for scarce slots. The paper arithmetic is in PAPER below and is asserted."""
from __future__ import annotations

import argparse
import itertools
import json

import offline
from offline import world

TOK = {"feed_token": "feedtok1", "scanner_token": "scantok1", "ops_token": "opstok1"}


def quarter(deps, releases, advisories, days, slots, exploited=None):
    """deps: [(id, crit, windows, {pkg: version})]; releases {pkg: [versions]} all on day 0;
    advisories [(id, pkg, [(introduced, fixed)], severity, likelihood)] on day 0;
    exploited {day: [advisory ids]}; slots int or per-day list."""
    slots = slots if isinstance(slots, list) else [slots] * days
    q = {"reset": {"teams": [{"team_id": "t01", "token": "teamtok1"}],
                   "deployments": [{"deployment_id": d, "team_id": "t01", "criticality": c,
                                    "windows": w} for d, c, w, _ in deps], **TOK},
         "initial": {d: dict(p) for d, _, _, p in deps},
         "days": [{"day": n, "releases": [], "advisories": [], "exploited": [], "deploys": [],
                   "changes": [], "tokens": [], "slots": slots[n]} for n in range(days)]}
    for pkg, versions in releases.items():
        q["days"][0]["releases"] += [{"package": pkg, "version": v, "day": 0} for v in versions]
    for aid, pkg, ranges, sev, lik in advisories:
        q["days"][0]["advisories"].append(
            {"advisory_id": aid, "package": pkg, "severity": sev, "likelihood": lik, "day": 0,
             "ranges": [{"introduced": i, "fixed": f} for i, f in ranges]})
    for day, ids in (exploited or {}).items():
        q["days"][day]["exploited"] += ids
    return q


V3 = ["1.0.0", "1.1.0", "1.2.0"]
ALL = list(range(7))


def scenarios():
    """name -> (quarter, rule it isolates)."""
    s = {}
    s["S1_version_choice"] = (quarter(
        [("d01", 1, ALL, {"lib001": "1.0.0"})], {"lib001": V3},
        [("A-1", "lib001", [("1.0.0", "1.1.0")], 50, 10),
         ("A-2", "lib001", [("1.0.0", "1.2.0")], 40, 10)], 3, 1),
        "one upgrade can close several advisories of a package (version choice)")
    s["S2_windows"] = (quarter(
        [("d01", 1, ALL, {"lib001": "1.0.0"}), ("d02", 1, [0], {"lib002": "1.0.0"})],
        {"lib001": V3, "lib002": V3},
        [("A-1", "lib001", [("1.0.0", "1.1.0")], 90, 10),
         ("A-2", "lib002", [("1.0.0", "1.1.0")], 80, 10)], 7, 1),
        "windows: a deployment open only today should go first")
    s["S3_exploited_likelihood"] = (quarter(
        [("d01", 1, [0, 2], {"lib001": "1.0.0"}), ("d02", 1, ALL, {"lib002": "1.0.0"})],
        {"lib001": V3, "lib002": V3},
        [("A-1", "lib001", [("1.0.0", "1.1.0")], 50, 900),
         ("A-2", "lib002", [("1.0.0", "1.1.0")], 55, 1)], 3, 1, {1: ["A-1"]}),
        "exploited x10 (likelihood 900 vs 1) with a closing window")
    ys = [(f"d{i:02}", 2, ALL, {"lib001": "1.0.0"}) for i in range(1, 10)]
    s["S4_overdue"] = (quarter(
        ys + [("d10", 1, [0, 2, 3, 4, 5, 6], {"lib002": "1.0.0"})],
        {"lib001": V3, "lib002": V3},
        [("A-1", "lib001", [("1.0.0", "1.1.0")], 50, 10),
         ("A-2", "lib002", [("1.0.0", "1.1.0")], 90, 10)], 10, 1),
        "overdue x5: severity 90 is due day 7; its deployment is closed on day 8")
    s["S5_same_pair"] = (quarter(
        [("d01", 1, ALL, {"lib001": "1.0.0"}), ("d02", 1, ALL, {"lib002": "1.0.0"})],
        {"lib001": V3, "lib002": V3},
        [("A-1", "lib001", [("1.0.0", "1.1.0")], 30, 10),
         ("A-2", "lib001", [("1.0.0", "1.1.0")], 30, 10),
         ("A-3", "lib002", [("1.0.0", "1.1.0")], 50, 10)], 2, 1),
        "one upgrade of a (deployment, package) closes two exposures at one slot")
    s["S7_compete"] = (quarter(
        [("d01", 5, [0], {"lib001": "1.0.0"}), ("d02", 1, ALL, {"lib002": "1.0.0"}),
         ("d03", 2, ALL, {"lib003": "1.0.0"})],
        {"lib001": V3, "lib002": V3, "lib003": V3},
        [("A-P", "lib001", [("1.0.0", "1.1.0")], 40, 10),
         ("A-Q", "lib002", [("1.0.0", "1.1.0")], 60, 900),
         ("A-R1", "lib003", [("1.0.0", "1.1.0")], 45, 10),
         ("A-R2", "lib003", [("1.0.0", "1.2.0")], 45, 10)], 4, [2, 1, 1, 0], {1: ["A-Q"]}),
        "windows, criticality, exploitation and version choice compete for 2+1+1 slots")
    return s


# (start policy loss, best loss) with the arithmetic
PAPER = {
    "S1_version_choice": (40, 0, "§14 d0 ->1.1.0 (A-2 sev40 stays): 40; d1 ->1.2.0: 0. "
                          "Best: d0 ->1.2.0 closes both: 0."),
    "S2_windows": (560, 90, "§14 d0 fixes d01 (90>80); d02 open only on weekday 0: 80 x 7 days = "
                   "560. Best: d0 d02, d1 d01: 90."),
    "S3_exploited_likelihood": (550, 55, "§14 d0 fixes A-2 (55>50): 50; d1 A-1 exploited, d01 "
                                "closed: 500; d2 fix: 0 -> 550. Best: d0 A-1 (lik 900): 55; d1 A-2: 0."),
    "S4_overdue": (4770, 4430, "§14: Y(100)>X(90) days 0-7 fix 8 Ys (800+..+100=3600 incl d8 last Y), "
                   "X 90x8=720, d8 X overdue & closed: 450 -> 4770. Best: X on d7: Ys "
                   "800..200 (d0-6)=3500 +200+100 = 3800, X 90x7=630 -> 4430."),
    "S5_same_pair": (60, 50, "§14 d0 fixes A-3 (50>30): A-1+A-2 = 60; d1: 0. Best: d0 d01 "
                     "closes 30+30: 50."),
    "S7_compete": (240, 60, "§14 d0 P(200), R1(90) ->1.1.0: R2 90 + Q 60 = 150; d1 Q exploited "
                   "600 fixed: R2 90; d2 R2: 0 -> 240. Best: d0 P + d03->1.2.0: Q 60; d1 Q: 0 -> 60."),
}


def best(q):
    """Exhaustive best loss (with the plans) under rules 3 and 4, knowing the future."""
    reset, days = q["reset"], q["days"]
    deps = {d["deployment_id"]: d for d in reset["deployments"]}
    rel = {}
    for r in days[0]["releases"]:
        rel.setdefault(r["package"], []).append(r["version"])
    advs = days[0]["advisories"]
    expl = {a: n for n, day in enumerate(days) for a in day["exploited"]}

    def held(run):
        return {(d, a["advisory_id"]) for (d, p), v in run
                for a in advs if a["package"] == p and world.inside(v, a["ranges"])}

    def options(day, run):
        pairs = []
        for (d, p), v in sorted(run.items()):
            if day % 7 in deps[d]["windows"]:
                newer = [x for x in rel.get(p, ()) if world.version(x) > world.version(v)]
                pairs.append(((d, p), newer))
        return pairs

    memo = {}

    def go(day, run, began):
        if day == len(days):
            return 0, []
        key = (day, run, tuple(sorted(began.items())))
        if key in memo:
            return memo[key]
        slots, opts, out = days[day]["slots"], options(day, dict(run)), None
        exp_now = held(run)
        for choice in itertools.product(*[[None] + vs for _, vs in opts]):
            n = sum(c is not None for c in choice)
            if n > slots:
                continue
            if n < slots and any(c is None and any(
                    (pair[0], a) in exp_now and a_pkg == pair[1] and any(
                        not world.inside(v, a_r) for v in vs)
                    for a, a_pkg, a_r in [(x["advisory_id"], x["package"], x["ranges"]) for x in advs])
                    for (pair, vs), c in zip(opts, choice)):
                continue        # rule 4
            nrun = dict(run)
            for (pair, _), c in zip(opts, choice):
                if c is not None:
                    nrun[pair] = c
            h = held(nrun.items())
            nb = {pa: began.get(pa, day) for pa in h}
            cost = sum(world.weight(deps[d]["criticality"], next(x["severity"] for x in advs
                       if x["advisory_id"] == a), expl.get(a), day,
                       world.fix_by(nb[(d, a)], next(x["severity"] for x in advs
                                                    if x["advisory_id"] == a))) for d, a in h)
            rest, plans = go(day + 1, tuple(sorted(nrun.items())), nb)
            if out is None or cost + rest < out[0]:
                ups = [{"deployment_id": pr[0], "package": pr[1], "version": c}
                       for (pr, _), c in zip(opts, choice) if c is not None]
                out = (cost + rest, [ups] + plans)
        memo[key] = out
        return out

    run0 = {(d, p): v for d, pk in q["initial"].items() for p, v in pk.items()}
    return go(0, tuple(sorted(run0.items())), {})


def main():
    """Check the paper, then optionally measure a revision."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    args = ap.parse_args()
    for name, (q, rule) in scenarios().items():
        paper_start, paper_best, why = PAPER[name]
        start = offline.start_loss(q)
        opt, plans = best(q)
        replay = offline.play(q, lambda w, day, slots, plans=plans: plans[day])
        row = {"scenario": name, "rule": rule, "start": start, "best": opt,
               "best_replayed": replay}
        assert (start, opt, replay) == (paper_start, paper_best, paper_best), (row, why)
        if args.url:
            service = world.Http(args.url)
            try:
                w = world.World(q, service, 1)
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
