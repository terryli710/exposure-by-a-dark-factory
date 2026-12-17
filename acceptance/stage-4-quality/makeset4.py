"""Make a stage-4 quarter set with start_loss: every profile of world_4.make_quarter (with interrupted) at its default
size and at world_3.largest(profile) (interrupted: as shared) (180 days, the longest), N fresh seeds each.
usage: makeset4.py OUT.json N   -> writes the set; seeds are drawn here and recorded."""
import json
import os
import secrets
import sys
import time
from multiprocessing import Pool

import offline4
from offline4 import world
import world_3


def one(job):
    kind, profile, sizes, seed = job
    t0 = time.monotonic()
    loss = offline4.start_loss(world.make_quarter(seed, profile=profile, **sizes))
    return {"kind": kind, "profile": profile, "sizes": sizes, "seed": seed, "start_loss": loss,
            "policy_s": round(time.monotonic() - t0, 1)}


def main(out, n):
    jobs, have = [], {}
    kept = []
    if os.path.exists(out + "l"):            # fill: keep the rows already made, make the rest
        with open(out + "l", encoding="utf-8") as fh:
            kept = [json.loads(line) for line in fh if line.strip()]
        for r in kept:
            have[r["kind"]] = have.get(r["kind"], 0) + 1
    for profile in world.PROFILES:
        for size in ("default", "largest"):
            sizes = {} if size == "default" else world_3.largest("shared" if profile == "interrupted" else profile)
            for _ in range(n - have.get("%s-%s" % (profile, size), 0)):
                jobs.append(("%s-%s" % (profile, size), profile, sizes, secrets.randbelow(10 ** 9)))
    rows = list(kept)
    with Pool(3) as pool, open(out + "l", "a", encoding="utf-8") as part:
        for row in pool.imap_unordered(one, jobs):   # rows kept as they finish (OUT.jsonl)
            rows.append(row)
            part.write(json.dumps(row) + "\n")
            part.flush()
    kinds = ["%s-%s" % (p, z) for p in world.PROFILES for z in ("default", "largest")]
    rows.sort(key=lambda r: kinds.index(r["kind"]))
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"note": "world_4.make_quarter(seed, profile=profile, **sizes); start_loss = loss of "
                           "spec stage 4 'A starting policy' (offline4.start_policy: stage 3's, accepted on the plan's day left off; P10 tie-break)",
                   "quarters": rows}, fh, indent=1)
    for r in rows:
        print(json.dumps(r))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
