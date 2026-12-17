"""Measure a running revision's plans against the stage-2 starting policy (spec stage 2, "A starting policy").

usage: measure2.py --url http://127.0.0.1:18310 --set measure-set.json   (fixed set)
       measure2.py --url http://127.0.0.1:18310 [--n 6] [--sizes default,largest] [--seeds 1,2]
       measure2.py --policy-only ...        (start_loss only, no service)

For each quarter: start_loss offline (offline2.py), then the revision plays it through the
simulator's World over HTTP (1 s per answer), then world.audit. Prints one line per quarter and
the mean and the worst quarter_score per size. Seeds are fresh unless given, and printed."""
from __future__ import annotations

import argparse
import json
import secrets
import time

import offline2 as offline
from offline2 import world

import held  # from SIM dir, on sys.path via offline  # noqa: E402


def sizes_of(name):
    """make_quarter sizes by name."""
    return {} if name == "default" else world.largest()


def main():
    """Run the measurement."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--sizes", default="default,largest")
    ap.add_argument("--seeds", default="")
    ap.add_argument("--policy-only", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--set", default="", help="measure-set.json: fixed quarters")
    args = ap.parse_args()
    rows = []
    if args.set:
        with open(args.set, encoding="utf-8") as fh:
            jobs = [(r["kind"], r["sizes"], r["seed"]) for r in json.load(fh)["quarters"]]
    else:
        jobs = [(size, sizes_of(size), seed) for size in args.sizes.split(",")
                for seed in ([int(s) for s in args.seeds.split(",") if s] or
                             [secrets.randbelow(10 ** 9) for _ in range(args.n)])]
    for kind, sizes, seed in jobs:
        q = world.make_quarter(seed, **sizes)
        t0 = time.monotonic()
        start = offline.start_loss(q)
        row = {"size": kind, "seed": seed, "start_loss": start,
               "policy_s": round(time.monotonic() - t0, 1)}
        if not args.policy_only:
            q = world.make_quarter(seed, **sizes)
            service = world.Http(args.url)
            t0 = time.monotonic()
            try:
                w = world.World(q, service, 2)
                w.play()
                world.audit(w)
                row["loss"] = w.result.loss
                row["score"] = held.quarter_score(w.result.loss, start)
            except Exception as error:  # pylint: disable=broad-exception-caught
                row.update(loss=None, score=0.0, broke=f"{type(error).__name__}: {error}"[:300])
            row.update(calls=service.calls, slowest_s=round(service.slowest, 3),
                       play_s=round(time.monotonic() - t0, 1))
            service.close()
        print(json.dumps(row), flush=True)
        rows.append(row)
    if not args.policy_only:
        for size in sorted({r["size"] for r in rows}) + ["ALL"]:
            got = [r for r in rows if size in ("ALL", r["size"])]
            scores = [r["score"] for r in got]
            ratio = [r["loss"] / r["start_loss"] for r in got if r.get("loss") is not None]
            print(json.dumps({"size": size, "quarters": len(got),
                              "mean_score": round(sum(scores) / len(scores), 1),
                              "worst_score": min(scores),
                              "worst_loss_over_start": round(max(ratio), 3) if ratio else None,
                              "not_better_than_start": sum(1 for r in got if r.get("loss") is None
                                                           or r["loss"] >= r["start_loss"])}))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)


if __name__ == "__main__":
    main()
