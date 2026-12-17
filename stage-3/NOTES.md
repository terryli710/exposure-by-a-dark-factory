# builder notes — stage 2

State: stage 2 opened 22:39 (ends 00:24). stage-2/ = copy of accepted stage-1 c7e3534
(commit 022813c). Features in 6d0d361. Offer 1 = 2a7713b (tester ACCEPT; auditor pending).
Improvement attempt 1 (lead's go, 23:5x): freeze-aware horizon gap, and open exposures
held as opened days (import time). Both are in the next commit with regression tests;
see DECISIONS.md. Left out on lead's word: the greedy shared-version units (+0.1).
Scratch: run/builder/q2 (with the greedy), run/builder/q2-report.md.
First work item of stage 3: snapshot plus log tail on import (hot crane at 7.5-9.2 s).

## Stage-1 assumptions the stage-2 text no longer guarantees (each dealt with in 6d0d361)
1. A package is identified by its name. Now the key is (ecosystem, name): `bodies._package`,
   `state.releases/release_text/yanked`, `Deployment.packages`, the advisory `ecosystem`
   field, and `planner._PackageView`. Structure changed: every package map is keyed by the
   pair.
2. A version is an int 3-tuple and its text equals its key. Now `app/versions.py` parses per
   ecosystem into an order key. Equal keys mean the same version (Q1). The text is kept as
   written: `release_text`, `Deployment.texts`, and the exposure text updated on a
   spelling-only scan (Q2). `validate.version` returns (key, text). `validate.vstr` is unused.
   Structure changed.
3. One upgrade = one slot (`planner.plan` cut at `slots` upgrades). Now slots are counted as
   Q4 says: non-plain shares one slot per (eco, pkg, version), plain takes one slot per upgrade.
   `planner._slot_key` builds units, and rules 3/4 are checked on slots. Structure changed.
4. Windows were the only reason to leave a deployment out of a plan. Now freezes also leave
   it out (`Deployment.frozen`, `planner._candidates/_preventive`), and yanked releases are
   never targets (`_PackageView.unyanked`, `_newest_unyanked`).
5. The export document is the stage-1 format. Now `store.verify_export` takes both formats.
   Stage-1 lines are flagged LEGACY, and their replay stores the response without
   `ecosystem`, so the stage-1 answers come back exactly (Q7). Fixture test:
   tests/test_stage2.py::test_stage1_import_replays_old_responses_q7.
6. Every record has one shape. Now each record carries `ecosystem`. Stage-1 plan upgrades
   recorded without it get `plain` (`state.add_plan`).

## Carry-over from stage 1 (still true)
- Global lock: writes and reads serialise (stage-1 measurement: max 0.37 s at 50 in flight).
- A fault while applying a write rebuilds state from the log under the lock. If the rebuild
  fails, the process exits.
- The log only grows. Import time grows with it (see the measurements below).
- S4 (stage-1 tuning pack) overdue timing was 70 short of the best result.

## What was run (container builder-s2, --cpus 2 --memory 3g, port 18201)
- pytest stage-2/tests (RUN.md command, EXPOSURE_URL=http://localhost:18201): 20 passed.
  In-image unittest tests.test_internal tests.test_versions: OK.
- seed_example.py → day 40, 20 open, 3 overdue, 7 exploited open.
- Dashboard (Playwright in df-harness-runner, --network container:builder-s2) at 375 and
  1280 px: before open, wrong token (team token → 403 message, no fleet), filled, and the
  wren filter. scrollWidth equals the viewport at both widths. No request goes to another
  host. The only console error is the expected 403.
- full_volume.py random 90 0.2 with ECO=crane (versions of 61 characters): worst scan 37 ms,
  plan 80 ms, summary 5 ms, exposures 2 ms, export 0.16 s, import 3.5 s (46 MB),
  436 MiB, restart to healthy 4.0 s, state equal after restart.
- full_volume.py hot 180 1.0 ECO=crane (one package, 3000 releases, 600 advisories x 10 ranges,
  all 300 deployments rescanned daily, 61-character crane versions; built against the method):
  180 days in 78.6 s. Export 205 MB. Import first took >30 s (client timeout): 10 of every
  16.5 s of replay went to crane parsing. Fix: versions.parse caches keys (lru_cache 65536,
  immutable tuples). Then rebuild 8.4 s in-process, and HTTP import 9.7 s / 10.0 s (load
  1.8), 1.27 GiB after two imports. At the 10 s import limit: an open item (see below).
- Empty fleet (reset with no teams) at 375 px: zeros, "Nothing exploited or overdue",
  "No open exposures".

## Assumptions (beyond rulings)
- Query `deployment_id` is checked after the `limit`/`after` shape (422 before 404).
- Unknown routes and methods give 404 not_found. HEAD is treated as GET.
- GET /dashboard needs no token. The page is not data. Every data request it makes sends the
  ops token in the Authorization header.

## Attempt 1 measurements (container builder-s2c, --cpus 2 --memory 3g)
- pytest stage-2/tests: 22 passed. In-image unittest: OK. The new freeze test fails on
  2a7713b (1 failed, 7 passed in test_stage2.py).
- Tester's regenerated scenarios T1-T6: 0, 60, 0, 60, 0, 180, audit None.
- Hot crane import (205 MB): 7.52 s and 7.72 s at load 9.7-11; 664 MiB, then 1.24 GiB.

## Dashboard screen notes (auditor, on 2a7713b): fixed in the commit after 698faba
- Service down: the fleet is hidden under the problem message. Checked in Playwright with
  /summary and /exposures aborted, then Refresh after unblocking (375 and 1280 px:
  summary-day hidden, 0 rows, dashboard-error hidden, problem shown, Refresh enabled,
  recovered to day 40). Empty fleet: "No open exposures" appears once. A 1-day-overdue
  exposure reads "Overdue 1 day". scrollWidth = 375 / 1280. No console errors.

## Open items / known notes
- Import on the adversarial hot crane log of 180 days: 9.7-10.0 s against the 10 s limit
  (stage 1, hot plain: 6.4 s). Random crane full volume, 90 days: 3.5 s (before the cache).
  Next: avoid parsing each line twice, and replay scans without rebuilding unchanged packages.
