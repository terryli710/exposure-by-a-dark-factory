# Stage 3 decisions

## Requirements on releases (app/bodies.py `_requires`, ruling P8)
`requires` is optional on POST /releases: a list of at most 10 objects. Each has exactly
`package` (another package of the release's ecosystem, named at most once) and `range` (§3,
in the ecosystem's order). Anything else is 422, including unknown keys in an entry (P8).
The record always shows `requires` (`[]` when none), with the entries as written. A repeated
release with other requirements is a different body, so it is a 409 like any other.
`State.requires[pkg][ver]` holds the parsed tuple. `State.req_bounds[pkg]` holds the sorted
distinct range bounds that any release requires of pkg (used by the plan search below).

## via (app/graph.py, rulings P1, P9, P11)
The edges of a deployment are the requirements listed by the release of each version it
runs, between packages it runs, whether or not they hold (P1). A package is top-level when
no other package it runs requires it. `via` of a package is the set of top-level packages
that reach it, itself included when top-level, given as names in package order (P11). It
is `[]` when no top-level package reaches it, for example inside a cycle (P9). `via` is
computed once per scan record, on first read, and cached on the record. A release record
never changes, so a scan's edges never change either. A scan that changes only via keeps the
exposure and its opened_day (P11), because exposures depend only on versions.

## Rule 3, third sentence, and rule 4 over sets (app/rule3.py, app/planner.py, P2, P3)
An assignment (the plan's upgrades of one deployment plus a candidate set) is allowed when,
after the upgrades are carried out together:
- every requirement of an upgraded package names a package the deployment runs (P2: a
  requirement on a package not run cannot hold), and its version after the plan is in range;
- every requirement on an upgraded package, of any package run (at its version after the
  plan), holds;
- the slots fit (shared non-plain slots, as in stage 2).
Windows, freezes and yanks are checked as before. Every set added to a plan goes through
`DepSearch.violation`, so **rule 3 holds for every plan**, whatever stops a search.

**Search.** `DepSearch.find(pkg, versions, max_cost)` is a depth-first search. It starts from
the target upgrade and adds only upgrades that a violated requirement forces:
- (a) an upgraded X requires Y and Y's version after the plan is out of range, so Y must
  move. If Y is already assigned, the branch is dead.
- (b) a package X that stays requires an upgraded U whose new version is out of range, so
  X must move.
*Completeness.* Let S be any allowed set that contains the target. Along the branch that
always picks S's version for the forced package, the current assignment A stays a subset of
S. Each forced package is in S: in case (a), if Y were not in S, Y's version after S would
be the run version, which is out of range. In case (b), if X were not in S, X stays, and
its requirement on U fails. S's version of that package is among the choices: it is
released, unyanked, newer than the version run, in range, and consistent with what is
placed. So the branch reaches an allowed subset of S, or S itself. If no branch finds a
set, none exists.
*Dedup* (`DepSearch.distinct`). Two versions of y with the same requirements, the same
position among the bounds of every range any release requires of y (`req_bounds`), and the
same slot cost (zero when the plan already moves y to that version elsewhere) pass and fail
the same checks in every assignment. Exchange one for the other in any allowed set and it
stays allowed. Only the first of each class is tried.
*Monotonicity* (one completion pass is enough). Suppose a (deployment, package) pair has no
allowed set given plan P, and P' contains P with more upgrades on other deployments or on
this one. If S were allowed for P', then S ∪ (P'_dep \ P_dep) would be allowed for P,
because the same final versions satisfy the same requirement checks and costs only grow.
Contradiction.

**Phases of `planner.plan`.**
1. Stage-2 ranking. Each pair tries its 3 best versions, with 2000 nodes each.
2. Zero-cost joins.
3. `_complete`, for rule 4. While slots are left, every candidate pair not on the plan (in
   window, not frozen, with an allowed version that closes an exposure) is first checked
   for a version that rule 3 allows alone (no search; about 20 us a pair). Then it is
   searched over all its distinct versions with no node limit, and any allowed set that
   fits is added.
4. Preventive upgrades in spare slots. Each is added alone, and only when rule 3 holds.

**Search limit, and what holds when it stops.** Nodes per placement are limited only in
phases 1-2, which are heuristics. The completion has no node limit, only a deadline:
`COMPLETE_SECONDS = 0.55` after the plan started, which protects the 1 s limit (the
ranked phases stop at 0.25 s).
- If the deadline stops the completion, the plan returned is the one built so far. It is
  allowed by rule 3 (every set was checked). Rule 4 can then fail: a pair not yet searched
  might have had an allowed set. This is the only way rule 4 can fail.
- Measured (tests/load/adversarial_plan.py): 300 deployments run 30 packages with 100
  releases each. Every release requires the next 10 packages in a 3-version window, so
  moving one package forces chains of moves with 3 distinct choices at each step.
  - MODE=dead: the last package's new releases need a package nobody runs, so no allowed
    set exists. Each search fails only deep in the chain, and the completion stops at its
    deadline. The plan (0.56 s) is empty, which is right here.
  - MODE=live: with 1000 slots the plan moves 33 deployments x 30 packages = 990 (the next
    set needs 30 more). With 18 slots and 1 slot it is empty, which is right: a 30-upgrade
    set does not fit.
  Each plan took 0.56-0.57 s.
  - MODE=mixed: dead, plus one late deployment with a low-ranked exposure that a single
    upgrade closes. Its upgrade is on the plan (the singleton sweep checks every pair
    before any search).
- **Where rule 4 can still fail.** Take a pair that needs two or more upgrades together,
  late in deployment order and ranked low, behind trap pairs whose searches use up both
  deadlines. Its set could be missed while a slot is left. I have not built this case.
  It needs data built against the search. Random data at full volume finishes the
  completion far below the deadline (NOTES.md). Tried and dropped: branching on the
  forced package with the fewest choices. The dead chain still ran to the deadline,
  because the time goes to the 9,000 pairs, not to the depth of one search. Next step:
  arc consistency on each deployment's version domains, shared between deployments that
  run the same versions, so that a trap pair fails without a search.

## Reading the past: as_of (app/state.py, app/history.py, rulings P4-P6, P11, P12)
- Validation order (P4). `as_of` is checked after token, caller, path id, limit and after.
  It must be a canonical decimal between the floor and the highest accepted day, else 422.
  Every caller allowed on the path may use it (P5).
- History kept:
  - every scan record of a deployment (`Deployment.scans`, `scan_days`), sharing the
    package-key objects and the released text objects;
  - (criticality, windows) by the day it applies from (`attrs`);
  - closed exposures in `history.Closed` (int32 rows: closed day, opened day, advisory
    index, package index, 16 bytes each, ordered by closed day).
- An exposure was open at the end of day x when opened <= x < closed. Exposures still open
  count when opened <= x. The version and via come from the scan in force at x. `exploited`
  means exploited_day <= x. P12 holds without extra state: a scan names only released
  versions, so every release whose requirements give via at x was published by the day
  of that scan, which is <= x.
- Past summaries are vectorised with numpy over the closed rows. They are cached (256
  days), because the end of a day before the highest accepted day can no longer change.
- Floor (P6). Importing a stage-1 or stage-2 document sets `State.floor` to its highest
  day, written into the log head, so it survives restart and the next stage-3 export. A
  reset has no floor.

## Import of stage-2 documents (P6, P7)
Stage-2 exports ("exposure-export-2") are replayed line by line with LEGACY level 2. Their
releases require nothing (P7), and remembered answers are kept without `requires`.
Repeating a stage-2 request with its key returns the stage-2 answer exactly
(tests/fixtures/stage2-*.json, made with the accepted stage-2 image 05f0c74).

## Carry-over N1: freezes as merged spans
`Deployment.add_freeze` merges overlapping and adjacent freezes into disjoint spans.
`frozen_until(day)` is a bisect, and `planner._next_gap` jumps over a whole span. Plan time
no longer grows with the number of freezes. See NOTES.md for the measurement.

## Carry-over N2: import time
Replay cost is per scanned package. A hot crane quarter is 54,000 scans x 30 packages,
72% of which change version on every scan. Changes:
- Scans look up release texts and the advisories that hold a version by the text as
  released (`State.by_text`, `hits_t`), not by the version key. A crane key is a nested
  tuple of about 70 parts, Python does not cache a tuple's hash, and hashing one took
  0.68 us against 0.03 us for a string.
- A scan's answer is kept as a `Reply` (the deployment, its attrs tuple, the scan record)
  and encoded only when its key comes again. On replay it is never encoded.
- One set of ids per scan instead of a list membership test (the scan was quadratic in the
  advisories held).
- `validate.obj` no longer builds sets per call.
- Closed exposures are batched per package (`Closed.add_many`).
In-process rebuild of the 205 MB hot crane log (57,799 lines): 38.8 s profiled at first,
then 7.9 s, now 5.1 s (decode 0.5, body checks 1.0, idempotency digest 0.6, apply 3.0).
Over HTTP at full volume: 8.9 s before, 6.1-6.4 s with a stage-2-style log (no digest),
and 5.1-5.4 s across ten imports of a stage-3 export (NOTES.md).

# Stage 2 decisions

## Versions (app/versions.py)
Each ecosystem parses into an order key; two texts are the same version exactly when their
keys are equal (Q1). The key is what is stored for ordering, ranges, and the "already
released" and "unknown release" checks. The text as written is what responses show (the
release's own text; a scan's text for what a deployment runs, Q2).
- plain: (major, minor, patch).
- wren: (major, minor, patch, pre). No pre-release ranks above any pre-release. Identifiers
  are compared one by one; numeric ones compare as numbers and rank above alphanumeric
  ones; a shorter list ranks first. Build metadata is ignored.
- heron: (epoch, release with trailing zeros dropped, phase dev < a < b < rc < final < post,
  number).
- crane: (epoch, upstream, revision with "0" if absent). Each part is compared in turns
  of non-digits (`~` < end < letters < other symbols) and digits (as numbers). The key pads
  each part to fixed pairs, so tuple comparison is the order.
Texts longer than 64 characters, or outside the grammar, are 422 validation_failed.
Parsed keys are cached per (ecosystem, text) (lru_cache, 65536 entries). Scans and replays
repeat the same texts, and a crane key costs about 7 us to build.

## Slots (app/planner.py, Q4)
Upgrades sharing (ecosystem, package, target version) share one slot when the ecosystem is
not plain; every plain upgrade is a slot of its own. Units (a slot and its upgrades) are
ranked by benefit and taken while slots remain. A unit always fits in one slot, so the plan
is short of `slots` only when every candidate unit has been taken. Hence rule 4 holds by
construction. Then zero-cost joins: a candidate pair whose best version is already the
target of a chosen unit joins that unit (no slot). Then preventive upgrades fill spare slots
as in stage 1, grouped by slot.

## Yanks and freezes
A yanked release is never a plan target, but scans may still report it. A frozen
deployment (a freeze covering the plan's day) is left out of plans like one out of window.
Freezes are never withdrawn, and identical freezes are allowed (Q9).

## Stage-1 import (Q7)
Stage-1 export documents ("exposure-export-1", their own HMAC secret) are accepted. Their
lines are replayed with a LEGACY flag, so remembered responses are stored without the
`ecosystem` field. Repeating a stage-1 request with its key therefore returns the stage-1
answer exactly. Everything read afterwards carries `ecosystem: "plain"`. New exports are
"exposure-export-2".

## Dashboard (app/dashboard.py, DESIGN.md)
One self-contained page at GET /dashboard: no external loads. The token is held in memory
only, and sent only in the Authorization header. Integers are parsed from the raw JSON text
as BigInt-safe strings, so they are shown exactly.

## Timing (container --cpus 2 --memory 3g)
See NOTES.md "What was run". The crane versions of 61 characters (the largest keys) at full
volume give a worst scan of 37 ms and a worst plan of 80 ms.

## Open exposures as opened days (app/state.py) — import time
An open exposure is held only as its opened day: `state.open[dep][pkg][adv] = opened_day`.
`fix_by` follows from the opened day and the severity, and `version` is the deployment's
current text for the package. Both are computed when read, so they cannot drift. A scan that
reports a package at the same version (in any spelling) leaves its exposures untouched.
A version change that is still held keeps each exposure's opened day (R12). The log format
is unchanged, so earlier exports still import.
Reason: replaying the log on import rebuilt one object per exposure per scan. On the hot
crane log of 180 days (205 MB, 57,799 lines) the import at the offer 2a7713b took 11.45 s
and 11.94 s at load 4.7-5.8, over the 10 s limit. With this change it takes 7.9-9.2 s
under the same load, and 7.5/7.7 s at load 9.7-11. Memory stays level at 1.24-1.25 GiB
after repeated imports. That is still above half the limit. The next step (stage 3) is a
snapshot plus the log tail on import, so that only the tail is replayed.
Regression test: tests/test_stage2.py::test_exposure_fields_derived_on_read_survive_import.

## Quality — improvement attempt 1 (world_2, tester's tuning pack)
Paper scenarios T1-T6 (start/best 150/0, 100/60, 300/0, 200/60, 30/0, 540/180). At
2a7713b all were at best except T4, freeze (200). Cause: the horizon gap counted days to
the next window and ignored freezes. d01, frozen on days 1-3, looked as if it could wait
one day, so day 0's one slot went to d02 and d01 stayed exposed until day 4. Change:
`planner._next_gap(dep, day)` is the number of days to the next window day that no freeze
covers (cap 200). It sets the horizon (gap + 7) and the preventive score. Now T1-T6 score
0, 60, 0, 60, 0, 180: all at best, with world_2.audit None.
Regression test: tests/test_stage2.py::test_freeze_shortens_the_horizon_gap, which fails
on 2a7713b.

Tuning set (14 quarters, held.quarter_score, total):
| variant | total |
|---|---|
| 2a7713b | 601.1 |
| + freeze-aware gap (this revision) | 601.1 (no quarter changes by more than 0.1) |
| + greedy shared-version units (best (package, version) over every pair it helps) | 601.2, left out: 0.1 is not worth the code |
| + likelihood as a flat chance of exploitation, factor 1 + 9 L/1000 | 590.0, rejected |
| bound: slots unlimited on every day | 856.9 |

Cause split: almost all of the gap to the bound is slot shortage (18 slots on weekdays and
6 on weekend days, for 200-300 deployments). It sits in the default, largest, long_default
and dense_short quarters, each 20-40 points below its unlimited score. Sharing versions
carries almost none of it. Likelihood does predict exploitation in these quarters
(L >= 300: about 60% exploited, about 10 days after publication; L < 100: about 5%). Used
flat over the horizon it hurt, so a timing-aware use is the next candidate. Carried forward
to stage 3: this bound and split.

# Stage 1 decisions (carried over)

## Storage
Append-only log of remembered requests (JSON lines, fsync before the response) over a base
(the reset body). Start, import and the "state broke" path replay the log through the same
functions as live requests; plan results are stored in the log, not recomputed.
Export = the log lines + HMAC digest; import verifies the digest (foreign or truncated
documents → 422, nothing changes).

## Planner (app/planner.py) — improvement attempt 1
No search, no work limit: per plan, for each (deployment in window, package with an open
exposure) the cost of every newer release is computed with numpy interval sums,
O(pairs × releases of the package). Worst measured: 18 ms on the hot shape (one package,
2901 releases, 600 advisories × 10 ranges), 74 ms with the most candidates the limits allow
(300 deployments always in window, all 30 packages exposed, 54k open exposures).
- Candidate pair: some newer release lies outside every range of at least one open exposure
  on it. All candidates are ranked, so rule 4 holds by construction (the plan is short of
  `slots` only when the candidate list is exhausted). Rule 3: only deployments in window,
  packages they run, released versions newer than the run one, one per pair, ≤ slots.
- Horizon D = gap + 7 days, gap = days to the deployment's next window (1..7).
- Version: among allowed releases (those that close ≥ 1 open exposure), the one with the
  least weight left over D (advisories still holding it keep their fix-by; advisories newly
  opened get a fresh fix-by and their own overdue days inside D); ties → newest.
- Rank: weight removed over D (closed − opened, 5× for days past fix_by, 10× exploited),
  × criticality; ties by deployment_id, package.

## Loss by cause and lower bound (published simulator world_1, seed 1)
Measured with an instrumented scratch copy (outside the repo): at each plan, every open
exposure the plan leaves open is put into one cause with its weight that day; the sum
matches the simulator's loss within 0.1 %. The world refuses plans over `slots`, so an
unlimited-slots run cannot be played; the bound is what nobody could avoid.

| cause (seed 1)                                 | gap horizon (fedf8af) | attempt 1 |
|---|---|---|
| unavoidable: first wait for a window            | 6.71M | 6.82M |
| unavoidable: no closing release yet             | 1.07M | 1.10M |
| slot shortage: candidate not chosen today       | 19.50M | 10.28M |
| slot shortage: waits after being skipped        | 16.76M | 19.18M |
| version choice                                  | 0.01M | 0.01M |
| total                                           | 44.05M | 37.35M |

Lower bound ≈ 7.8M. Slots are full on every plan (36 weekdays, 12 weekends): the rest is
slot shortage; in attempt 1 about 11M of it is multiplier excess (overdue ≈ 6.8M,
exploited ≈ 4.3M). Version choice costs nothing. Not done: a full-hindsight bound.

## Strategies compared (loss; seeds 1-3 tuned on, 4-9 held out)
| strategy | 1 | 2 | 3 | sum 1-3 | sum 4-9 |
|---|---|---|---|---|---|
| §14 starting policy (throwaway copy) | 71.93M | 71.67M | 79.36M | 222.95M | 403.86M |
| horizon = gap (fedf8af) | 44.05M | 40.29M | 41.37M | 125.71M | 209.15M |
| horizon gap+3 | 37.28M | 33.21M | 35.32M | 105.81M | |
| **horizon gap+7 (this)** | 37.35M | 32.85M | 34.39M | 104.59M | 180.85M |
| horizon gap+14 | 37.74M | 33.06M | 35.61M | 106.41M | |
| horizon gap+30 | 38.60M | 34.32M | 37.39M | 110.31M | |
| horizon max(gap,7) | 38.05M | 32.90M | 35.50M | 106.45M | |
| favour rare windows: max(gap,14) × gap/D | 44.59M | 41.16M | 40.69M | 126.44M | |
| ties → oldest version | 49.73M | 41.18M | 43.61M | 134.52M | |
| look-ahead: simulate next 21 days of slots | 45.79M | 41.01M | 44.43M | 131.23M | |
| learned exploitation hazard from `likelihood` + gap+7 | 37.04M | 33.57M | 33.22M | 103.82M | 180.98M |

- Uses every action: version choice already ≈ 0 loss; upgrades that close nothing never help.
- Weighs later possibilities: the 21-day look-ahead is worse (it pushes low-rate items that
  would never be served ahead of high-rate items due tomorrow).
- Learns from the run: `likelihood` predicts exploitation strongly, but the learned hazard is
  neutral on held-out seeds, so it is left out.
Held out, per seed (this / §14): 33.90/65.83, 27.04/69.92, 24.71/60.18, 37.70/80.30,
30.92/59.82, 26.58/67.80 — ratio 0.40-0.52, never worse than §14 or than fedf8af.

## Improvement attempt 2: preventive upgrades in spare slots
Tester's tuning pack (14 quarters disjoint from the measurement set, start_loss = exact §14;
paper scenarios S1-S7). On the slot-rich kinds (small, sparse_long) attempt 1's loss is
85-95 % "window" (an exposure opened while its deployment's windows are closed waits for
the next one) and "nofix"; slots are spare on most days, so ranking and version choice
cannot reduce it once the exposure is open. The only lever is prevention: with spare slots,
move packages of deployments in window to the newest release that no advisory holds, so an
advisory published later finds them outside its ranges. Ranked by criticality ×
(advisories known on the package + 1) × days to the next window. Added only after every
candidate (rule 4 untouched); each is a newer released version of a package the
deployment runs, one per pair, within `slots` (rule 3).

Score = held.quarter_score (100 × (1 − loss/start_loss)), tester's tuning set:
| quarter | attempt 1 | attempt 2 |
|---|---|---|
| small 63097361 | 23.0 | 25.8 |
| small 298382038 | 26.1 | 42.5 |
| sparse_long 128574189 | 27.5 | 31.6 |
| sparse_long 269812892 | 13.1 | 18.9 |
| default 936262639 / 876757399 / 356385415 | 58.2 / 60.4 / 52.4 | 58.3 / 61.3 / 52.4 |
| dense_short 695739880 / 110523188 | 42.7 / 39.7 | 42.8 / 39.8 |
| largest 735888844 / 918527748 / 516764533 | 56.4 / 61.8 / 55.4 | 56.4 / 61.7 / 55.4 |
| long_default 409278060 / 738110873 | 64.7 / 63.6 | 64.8 / 64.1 |
Paper scenarios unchanged: S1 0, S2 90, S3 55, S5 50, S7 60 (all best), S4 4500 (best 4430:
the horizon gap+7 makes the severity-90 exposure urgent one day before its last day).
Also tried: rank by criticality × releases behind; rank without the gap factor (25.7 / 42.4
/ 31.1 / 18.6 on the slot-rich four); a capacity-aware horizon (expected wait from the
slots of past plans per weekday) gained 1.2 % on seeds 1-3 but was not carried forward
in time to verify on held-out quarters.
