ACCEPT

# Auditor verdict, stage 1, revision bcbb4a19b82483eb2b83c8326ed213e3eb8edea1 (final candidate)

I found no rejecting problem. This revision is 9158280 (which I accepted) plus the preventive step in `planner.py` and the removal of the tracked `.pyc`.

## Preventive step (`app/planner.py`, `_preventive`)

I read the code, then checked it against my own model.
- Rule 3 holds by construction, and my checks agree:
  - Only deployments whose windows include the day take part.
  - Only packages the deployment runs, and each pair at most once.
  - The target is the package's newest release, taken only when it is newer than the one run.
  - `state.advisories_holding` is cached per version. It is kept current when an advisory is published (`state.py:164`).
  - The total never exceeds `slots`.
- Rule 4 is untouched: the step runs only when `slots - len(candidates) > 0`, after every closing candidate is already in the plan. A plan with fewer than `slots` upgrades never leaves a closable pair out.
- Evidence:
  - `oracle.py` seeds 21, 22 and 23, 1,500 steps each, 4,900–5,800 requests each, with SIGKILL and restart every 400 steps. Every plan was checked against my model for rules 3 and 4, the `slots` limit and duplicates. Slots include 1000, so the spare slots are used. No mismatch.
  - `fullsize.py` seeds 7 (with kill restarts at days 60 and 120) and 8 at full volume: 20 teams, 300 deployments × 30 packages, 100 packages, 3,000 releases, 600 advisories, 180 days. All reads and plans match my model, plus export and import.
  - `hot.py` with 2,900 releases, 600 advisories and 165,374 open exposures, and 100 releases with 600 advisories: OK.

## Timing at full volume

- `prevtime.py` is the worst shape for the new step: 300 deployments in window every day, 30 packages each, 3,000 releases, 600 advisories, slots 1000 (9,000 pairs).
  - With no advisory holding any release: 0.004–0.006 s per plan.
  - With advisories holding old versions: 0.057–0.071 s per plan.
- The slowest `POST /plans` in `fullsize.py` was 0.060 s. All other kinds were under 0.02 s.
- 50-thread mixed load for 40 s on full-size state: 123,771 requests, p50 15 ms, p99 33 ms, max 66 ms, 0 errors.
- Restart after SIGKILL at full data: healthy in 1.2 s. Export 0.03 s (9.9 MB), reset plus import 0.41 s.

## Rest re-run

- `edges.py` (about 150 checks): the same 3 expectations of my own that were wrong at fedf8af and 9158280 (a replayed refusal is correctly stale_time). The exact `Bearer` rule (R16) holds: `bearer x` gives 401.
- `conc.py`: parallel identical and competing requests give one effect. After SIGKILL in the middle of 8 parallel writers, every retry with its key gives a first outcome or a recorded replay, with no duplicate effect.
  - The check "only accepted releases stored" still prints FAIL. The expectation is wrong: remembered stale refusals are legitimately in the export log.
- `fuzz5xx.py`: about 600 hostile requests, no 5xx and no hang. The only exceptions were client-side encoding errors in my own tool.
- `RUN.md` followed verbatim on port 18401: `/health` 200. A container with `--network none` also serves `/health`.

## `.pyc` removal

`git ls-tree -r bcbb4a1` shows no `.pyc` or `__pycache__` path. `.gitignore` lists `__pycache__/`. The note from 9158280 is closed.

## Notes (do not reject)

None new.

## Known limits

None.

## Screen

No screen at stage 1 (HTTP API only).

## Obligations

The same 127 obligations in `audit/stage-1.md` were re-checked at this revision for what the change could touch (3–9, 12, 18, 19, 22, 23, 96–107). Evidence is as above.
