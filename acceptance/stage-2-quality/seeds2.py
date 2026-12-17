"""Draw the two disjoint stage-2 quarter sets once and write them with their starting-policy losses.

measure-set.json  fixed measurement set, the same for every attempt (kept by tester)
tuning-set.json   disjoint set handed to builder for tuning
Kinds cover every size world_2.make_quarter can make within spec §2: its default, the largest
(world_1.largest, 180 days), long, dense, small, sparse, and a tiny quarter whose package count
makes world_2.Quarter.keys move shared names by two ecosystems. Run once; refuses to overwrite."""
from __future__ import annotations

import json
import os
import secrets

import offline2
from offline2 import world

KINDS = {
    "default": {},
    "largest": world.largest(),
    "long_default": {"days": 180},
    "dense_short": {"deployments": 300, "teams": 20, "packages": 100, "advisories": 600, "days": 90},
    "small": {"deployments": 50, "teams": 4, "packages": 30, "advisories": 100, "days": 90},
    "sparse_long": {"deployments": 100, "teams": 8, "packages": 100, "advisories": 150, "days": 180},
    "tiny_shift": {"deployments": 40, "teams": 2, "packages": 11, "advisories": 60, "days": 60},
}
MEASURE = {"default": 3, "largest": 3, "long_default": 2, "dense_short": 2, "small": 2,
           "sparse_long": 2, "tiny_shift": 2}
TUNING = {"default": 2, "largest": 2, "long_default": 2, "dense_short": 2, "small": 2,
          "sparse_long": 2, "tiny_shift": 2}


def draw(counts, used):
    """Rows of fresh seeds per kind, none in `used`."""
    rows = []
    for kind, n in counts.items():
        for _ in range(n):
            seed = secrets.randbelow(10 ** 9)
            while seed in used:
                seed = secrets.randbelow(10 ** 9)
            used.add(seed)
            q = world.make_quarter(seed, **KINDS[kind])
            rows.append({"kind": kind, "sizes": KINDS[kind], "seed": seed,
                         "start_loss": offline2.start_loss(q)})
            print(json.dumps(rows[-1]), flush=True)
    return rows


def main():
    """Write both sets."""
    for name in ("measure-set.json", "tuning-set.json"):
        if os.path.exists(name):
            raise SystemExit(f"{name} exists")
    used: set[int] = set()
    measure = draw(MEASURE, used)
    tuning = draw(TUNING, used)
    assert not {r["seed"] for r in measure} & {r["seed"] for r in tuning}
    note = ("make_quarter(seed, **sizes) from challenges/exposure/test/world_2.py; start_loss = loss of "
            "the stage-2 starting policy (spec stage 2, 'A starting policy') on that quarter, played by "
            "world_2.World(quarter, service, 2)")
    for name, rows in (("measure-set.json", measure), ("tuning-set.json", tuning)):
        with open(name, "w", encoding="utf-8") as fh:
            json.dump({"note": note, "quarters": rows}, fh, indent=1)


if __name__ == "__main__":
    main()
