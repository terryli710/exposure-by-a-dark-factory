ACCEPT

# Stage 1 verdict: bcbb4a19b82483eb2b83c8326ed213e3eb8edea1 (tester), final candidate of stage 1

This revision is 9158280 (accepted) plus one commit:
- spare slots now go to preventive upgrades;
- the tracked .pyc is removed.

Method: fresh clone at the hash, `docker build --no-cache`, RUN.md followed with tester ports, and every
container run with `--cpus 2 --memory 3g`.

- **Sealed suite** (digest b33c9d20aa5fdd424d58ef6cf0a1fd4674b75cf3977247e107640016c8fb0a96): **461 of 461 passed**
  at 22:24, load 1.7. Logs in tester/runs/1-bcbb4a19-222442/.
- **Check command:** stage 1 passes 8/8, claimed stage 1
  (report /Users/Shared/dark-factory/workspace/run/checks/tester-1-bcbb4a19-222442/report.json).
- **.pyc removal:** `git ls-tree -r --name-only bcbb4a1 stage-1 | grep -c pyc` gives 0.

## Findings

None.

## Known limits

None.

## Rules 3 and 4 with the new step

- **Code reading.** `_preventive` runs only with what is left after every candidate (`spare = slots - len(chosen)`).
  - It skips pairs already in the plan.
  - It takes only deployments whose windows include the day.
  - It takes only packages the deployment runs.
  - It takes only `rel[-1] > cur`.
  - It caps at `spare`.

  Rule 3 holds. Rule 4 is untouched, since every closing pair is already in the plan when spare > 0.
- **Built shape** (`stage-1-quality/timing_spare.py`).
  - Setup: 300 deployments × 30 packages; advisories only on 10 packages; 225 closing pairs; about 8,800 pairs
    eligible for spare slots.
  - Slots 1000: all 225 closing pairs are in the plan, plus 775 preventive upgrades, all to the newest
    release.
  - Slots 999: the same, with 774 preventive.
  - Slots 1: one upgrade.
  - Every upgrade is newer than what the deployment runs, at most one per pair, and exactly `slots` upgrades.
- **The simulator's rule checks** (world_1 checks rules 3 and 4 on every plan) passed on all 22 quarters
  played below.
- **Planted faults in the new step**, one per throwaway copy (`tester/faults2.sh`, `faults3.sh`):

  | fault | result |
  |---|---|
  | preventive ignores windows | CAUGHT by test_domain::test_change_weights_windows_and_fix_by |
  | preventive to a version not newer | CAUGHT by test_random::test_random_sequence_matches_model[1] |
  | preventive repeats a pair already in the plan | CAUGHT by test_domain::test_plan_windows_mod_7 |
  | preventive taken before candidates | survived, as it should: the plan stays full, so rules 3 and 4 still hold (quality only) |

- **builder's regression test:** `tests/test_api.py::test_spare_slots_go_to_preventive_upgrades` passes
  (14 of 14 in test_api.py against the image).

## Timing and memory (no finding, nothing over half a limit)

All measured at 22:25–22:26, load 2.7–3.3, with the auditor's service running.

| shape | slowest plan | slowest read | import |
|---|---|---|---|
| spare (above) | 0.037 s | 0.048 s | 0.037 s |
| wide (9,000 closing candidates, 54,000 exposures) | 0.077 s | 0.103 s | 0.069 s |
| hot (180,000 exposures, 2,901 releases) | 0.068 s | 0.108 s | 0.228 s |

- On the hot shape, 50 simultaneous summaries take at most 0.058 s.
- Every plan above was answered while 50 reads were in flight.
- Memory after each of 10 full replacements of the data, in one container: 22.7, 68.6, 75.1, 76.5, 77.3, 76.3,
  79.1, 79.0, 71.1, 76.7, 75.1 MiB of 3 GiB. Flat.

## Notes (no sentence broken)

- N1. RUN.md's test command `EXPOSURE_URL=http://localhost:8080 python -m pytest -q stage-1/tests` stops at
  collection: `tests/test_internal.py` fails with `ModuleNotFoundError: No module named 'app'`.
  - That file needs the image's numpy and `app` on the path, as its own docstring says.
  - A maintainer who follows RUN.md word for word gets an error. The fix is a separate line in RUN.md, or a
    pytest marker/conftest.
  - It was already present at 9158280 (since c33493f), and I missed it there.
- N2–N4 carry over from 9158280:
  - one global lock around every request;
  - on an unexpected exception, the state is rebuilt from the log under the lock before the 500;
  - the log only grows.

Decision quality (it is not part of this verdict) follows in my message to lead. On measure-set.json:
mean 49.8 (9158280: 46.9), worst 16.3 (8.5), and no quarter is not better than the starting policy.
