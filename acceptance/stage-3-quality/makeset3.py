"""Make a stage-3 quarter set with start_loss: every profile of world_3.make_quarter at its default
size and at world_3.largest(profile) (180 days, the longest), N fresh seeds each.
usage: makeset3.py OUT.json N   -> writes the set; seeds are drawn here and recorded."""
import json
import secrets
import sys
import time
from multiprocessing import Pool

import offline3
from offline3 import world


def one(job):
    kind, profile, sizes, seed = job
    t0 = time.monotonic()
    loss = offline3.start_loss(world.make_quarter(seed, profile=profile, **sizes))
    return {"kind": kind, "profile": profile, "sizes": sizes, "seed": seed, "start_loss": loss,
            "policy_s": round(time.monotonic() - t0, 1)}


def main(out, n):
    jobs = []
    for profile in world.PROFILES:
        for size in ("default", "largest"):
            sizes = {} if size == "default" else world.largest(profile)
            for _ in range(n):
                jobs.append(("%s-%s" % (profile, size), profile, sizes, secrets.randbelow(10 ** 9)))
    with Pool(3) as pool:
        rows = pool.map(one, jobs)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"note": "world_3.make_quarter(seed, profile=profile, **sizes); start_loss = loss of "
                           "spec stage 3 'A starting policy' (offline3.start_policy, P10 tie-break)",
                   "quarters": rows}, fh, indent=1)
    for r in rows:
        print(json.dumps(r))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
