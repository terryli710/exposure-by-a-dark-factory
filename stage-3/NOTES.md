# builder notes — stage 3

State: stage 3 opened 00:12 (ends 03:42). stage-3/ = copy of accepted stage-2 05f0c74
(commit dad0f78). Features + tests in 8c6d2d8. Next: docs, measurements, offer (~02:00).
Simulator runner and the starting-policy stand-in (measurement only, outside the folder):
run/builder/run3.py, run/builder/s3start (container builder-start, port 18203).

## Stage-2 assumptions the stage-3 text no longer guarantees (each dealt with in 8c6d2d8)
1. One upgrade is always allowed alone (rule 3 was windows, freezes, yanks, newer version).
   Now an upgrade can break a requirement of or on it, so a pair may need other upgrades with
   it, or none can be allowed. Place: `planner.plan` took ranked units blindly, and
   `planner._preventive` / `_joins` added single upgrades. Structure changed: the plan is
   built through `rule3.Build` + `rule3.DepSearch`, which checks rule 3 for every set added.
2. Rule 4 held by construction ("a unit always fits one slot, so fewer slots means every
   candidate is on the plan"). Now it needs a search over sets of upgrades of one deployment
   (P3). Place: `planner.plan` docstring and loop. Structure changed: `planner._complete`.
3. Reads show only the present. Now `as_of` reads need the past: criticality and windows
   (`Deployment.attrs`), each scan (`Deployment.scans`), and closed exposures
   (`State.ended`). Place: `state.Deployment`, `State.scan/change/_close`, `State.summary`
   (the cache only knew the current day). Structure changed.
4. A release record is {ecosystem, package, version, day}. Now it always carries `requires`
   (`State.add_release`), and the idempotent replay compares the stored response, so a
   repeated release with other requirements is a 409 like any other different body.
5. An exposure has no `via`. Now `via` depends on the whole scan (`graph.via_map`), computed
   once per scan and cached on the Scan (`State.via_of`).
6. Two export formats (stage 1 and 2). Now three: `store.EARLIER_FORMATS`; the LEGACY level
   decides what is dropped from replayed answers (`service._NEWER_KEYS`: level 1 drops
   ecosystem and requires; level 2 drops requires).
7. `Deployment.freezes` was a list scanned per day (stage-2 note N1). Now merged spans
   (`Deployment.add_freeze`, `frozen_until`), and `planner._next_gap` jumps over them.
8. No floor on what can be read. Now an import of an earlier stage's document sets
   `State.floor` to its highest day (P6), written into the log head so it survives restart
   and the next export.
9. Freeze `until` was only compared to the plan day; nothing else read the past. Unchanged.

## Carry-over (still true)
- Global lock: writes and reads serialise.
- A fault while applying a write rebuilds state from the log under the lock; if that fails,
  the process exits.
- The log only grows; import time grows with it.

## Measurements (container --cpus 2 --memory 3g)
- See DECISIONS.md "Stage 3 timing" for numbers.

## Open items
- none yet
