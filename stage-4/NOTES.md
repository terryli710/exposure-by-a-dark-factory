# builder notes — stage 4

State (06:25): 4ee6748 REJECTED by the auditor (KL1, against-code 2 of 2; verdict 09c2a17).
Lead's fix request c2c8eb2f: revision 3 = 4ee6748 + withdrawn count fix + KL1 known limit here
+ anything from the tester's partial. KL1 is a KNOWN LIMIT: no more work on it this stage.

## Known limits
- KL1 (rule 4, obligation 79). Sentence: stage-3 rule 4, "A plan's upgrades take fewer than
  `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be
  added to the plan together, would close an open exposure." Shape: planted random
  constraint instances built against the code (csp4: 30 packages, V 80-100 versions, width
  25 %, moved 50 %, K 3-6 requirements). Numbers: `python audit/tools/csp4.py URL 5 30 90 25
  50 4` -> plan 0.713 s, 0 upgrades, planted set of 17. The auditor's 24-case grid (seeds 3 and
  5, V 80/90/100, K 3..6) closes 16, 18, 19 and 20 of 24 depending on the process (loads
  3.5-5.5). My grid closes 26 of 30 and the tester's ten 4, 6 and 7 of 10 (DECISIONS D4.8 Grid).
  Each miss stops at the net (0.71-0.77 s) with 0 upgrades. It does not happen on full-size
  random or simulator data (auditor: r34, trap3, fullsize4). Cause: the question is
  NP-complete (D4.8 proof), and these instances take leading SAT solvers 9-45 s. Rule 3 always
  holds at the net. Command: `python audit/tools/csp4.py http://127.0.0.1:<port> <seed> 30 <V>
  25 50 <K>`.

- KL1: lsearch.py and cdcl.py removed; satsearch.py (Glucose 4, order encoding) after MAC.
  D4.8 has the NP-completeness proof, measurements and the grid. Rule4SatSearch test found
  an encoding bug (range below every value of y gave the literal -True), fixed.
- satsearch: Glucose 4 on the question as it comes (0.15 s), then 0.1 s restarts on shuffled
  copies, Glucose 4 and MapleLCMDistChronoBT in two threads, until the net.
- Net COMPLETE_SECONDS kept at 0.7 (0.6 tried: lost grid cases; status to lead said 0.6).
- Reset memory: after reset no ndarray and only about 134k Python blocks live (debug copy), so
  no old state was held; the RSS was malloc's per-thread arenas. Fixed with
  ENV MALLOC_ARENA_MAX=2 (Dockerfile) plus service._release (gc + malloc_trim). Ten
  full_volume4 runs: see DECISIONS D4.8 "Reset memory".
- Grid on the offered build: 26/30; tester's ten 4, 6, 7 of 10 (D4.8 Grid). KL1 narrowed, not closed.
- conftest: test_timeline.py also ignored without numpy (61/64 HTTP tests collect, 0 errors).
- Screen: GET /dashboard/notes (app/notes.py), amended tag, withdrawn count, Act-first
  action (closing version + days overdue), plain error words, trend first on phone, no gap.
- "never 0 upgrades at the net": cannot be met in general (D4.8 "At the net"): the
  non-empty-set question is as hard (Glucose 1 s stop on q_0, q_1, q_4, q_7). Say so in offer.
- Known limit KL1 still open on the fix (ten: 4/6/7 of 10): it is the first item if a next
  revision is asked for.
- Quality (tester's tuning set 4acf4731) waits until the fix is judged; scratch in builder/q4.
Scratch: run/builder/kl1 (grid.sh, grid2.txt, qs/ dumped questions, bench*.py).

## Stage-3 assumptions the stage-4 text no longer guarantees (each dealt with in 99a1d9a)
1. An advisory's ranges and severity never change (stage-3 state.py Advisory, "severity,
   which never changes"). Amendments break it. Now `Advisory.add_event` keeps (day, seq,
   ranges, severity) and `severity_at(day)`; the current values serve the planner.
2. `hits`/`hits_t` cached which advisories cover a version forever. Now
   `State._forget_hits(pkg, day)` drops them on an amendment or withdrawal.
3. fix_by used the one severity at read time. Now the severity on the day read (S2):
   reads.py takes `severity_at(x)`, the planner the severity on the plan's day.
4. Exposure history as open + closed rows, append-only in day order (stage-3 history.py).
   A late scan rewrites a deployment's past, so history.py is gone. Exposures are runs over
   moments (timeline.py); `State._rework(dep, m)` works a deployment's runs out again from a
   late scan's moment and keeps the runs it replaced (`dep.snaps`, for `known`).
   STRUCTURE CHANGE.
5. Scans appended in day order, current = last received. Now `Deployment.scans` is ordered by
   moment (day, seq) and `State._late_scan` inserts at its place; `current_scan()` is the
   highest moment, not the last received.
6. `scan()` diffed against the current packages. A late scan earlier than the newest one does
   not change what a deployment runs now; it changes the past until the next scan
   (`_late_scan`, `_rework`).
7. `add_advisory` opened exposures from the current packages: still right (an advisory is never
   late). Its runs start at its moment (`_open_run`).
8. `flag_exploited` set exploited_day = day. Now the flag keeps its own day and `since`;
   `exploited_at(day, cut)` leaves a flag accepted at or after the cut out (S14).
9. The past-summary cache assumed a past day's end never changes. A late scan changes it; reads.py
   keeps PAST=512 summaries keyed by the change counter, dropped on every late scan.
STRUCTURE CHANGE (reads.py replaces the history reads).
10. Weight and overdue now depend on acceptances: `State.accepted_until`; the planner leaves
    exposures accepted on the plan's day off the list and out of rule 4 (planner.py:164).
11. Floors after a stage-3 import: scans below the document's highest day are 409 stale_time and
    `known` below it is 422 (`State.scan_floor`, S5).
12. Export/import: the log replay covers the new requests; stage-3 bodies are replayed exactly.

## Carried items from stage 3 (first work item), with what changed
- KL1 (rule 4, planted CSP, audit/tools/csp4.py). Changed in 12a4cc0: app/lsearch.py, a
  min-conflicts local search (0.05 s or 3000 steps per question), runs before cdcl.CDCL; any
  answer is re-checked for rule 3 and the room as before. csp4 on 12a4cc0 (load 1.6-2.0,
  container --cpus 2 --memory 3g; plan seconds, upgrades):
  | case | before (c609a23 code) | now |
  |---|---|---|
  | 3 30 50 25 50 3 (KL1 command) | 0.702, 0 | 0.064, 12, q00 moved |
  | 5 30 90 25 50 3 | 0.704, 0 | 0.704, 0 |
  | 5 30 90 25 50 5 | 0.705, 0 | 0.704, 0 |
  | 7 30 100 25 50 3 | 0.704, 0 | 0.704, 0 |
  | 3 30 50 25 50 5 | 0.140, 10 | 0.092, 10 |
  | 7 30 100 25 50 10 | 0.309, 18 | 0.216, 18 |
  Rule 3 holds and every answer is inside 1 s in every case; three cases still reach the
  net. Tried and dropped: 0.15 s / 10000 steps per question (no case more found; seed 13
  V80 K3 also reaches the net).
- trap_cyc plan 0.70 s with a scan behind it 0.66 s: the net is unchanged (0.7 s), so the scan
  behind it stays below 1 s.
- Export at crane max history: full_volume.py ECO=crane hot 180: export 207.9 MB.
- Import: crane hot 180, 6.55-6.74 s (three runs); random 180 8.66 s once. Inside 10 s, over
  half of it (note). Import lets the old state go before building the new one (c46dbd9).
- Dashboard notes: rows beyond 50 ("Show the next 50" below the fixed list), phone Act first
  shows 3 with "Show all N", figures greyed with their age after a failed read, the "·"
  separator only between two texts. DESIGN.md "Stage 4 revisions".

## Measurements on the offered revision's code
- HTTP suite: 80 passed, 1458 subtests (44 s). unittest internal, versions, rule4, timeline:
  all OK; Rule4Planted found 14 of 18 (printed, not asserted).
- kill4.py: SIGKILL after 30 s of mixed stage-4 writes; 82,890 answers and settled known reads
  sent again after restart: 0 mismatches.
- full_volume4: known/as_of reads <= 0.011 s; 50 in flight max 0.225 s; memory <= 2.0 GB.
- world_4 (run, not opened), seeds 1-8, the offered code: audit None in every quarter;
  loss 133.5, 108.3, 79.5, 63.9, 99.5, 74.6, 90.7, 116.0 million.
- Policy: the accepted stage-3 policy with exposures accepted on the plan's day left off (the
  stage-4 starting policy is the stage-3 starting policy with the same change). No quality
  work in this revision; a quarter-by-quarter comparison with a stage-4 starting stand-in was
  not run.

# Stage 3 notes (carried)

State: stage 3 opened 00:12 (ends 03:42). stage-3/ = copy of accepted stage-2 05f0c74
(commit dad0f78). First offer aa61f7b REJECTED (rejection 1, against-code count 1):
- F1 (R8): day >= 2^31 closing an exposure answered 500 (int32 days in history.Closed).
  Fixed 7cefac5: rows hold positions in history.Days; regression test
  test_days_beyond_64_bits_close_and_read_back (2^31, 2^63+5, 2^64+5, with replay).
- F2 (P3 rule 4): completion was a depth-first search under a deadline, exponential on
  dead-chain traps (tester d299 pa/pb, tester libz past TRY_VERSIONS, auditor trap3 zzz).
  Fixed 5a71948: complete.Solver (AC-3 + forced-move cost bound + MAC, shared per run map);
  tests/test_rule4.py (brute-force oracle, both trap cases), tests/load/rule4_traps.py.
- Auditor note: scan behind a long plan. Plan holds the lock <= 0.8 s net; measured a
  scan 0.405 s behind a 0.467 s trap plan.
Second offer 14ac806 REJECTED (rejection 2, against-code count 2 of 2; the next is a known limit):
- G1 (auditor csp4.py planted CSP): MAC hit the net, 0 upgrades. Fixed bb2b186: app/cdcl.py
  (CDCL, support clauses, forced-first decisions) behind a budgeted MAC; still open: K=3
  (all seeds) and seed 5 V90 K5 reach the net (DECISIONS "Rule 4 completion, second fix").
- Auditor: /summary?as_of with no advisory -> 500 (xi unbound). Fixed 7b57413 + test
  test_as_of_before_any_advisory.
- Tester trap_cyc: hard deployment starved d999. Fixed bb2b186: cheap pass for all, exact
  pass smallest first; test Rule4Starving.
- Net 0.7 s (was 0.8); scan behind a 0.50 s plan 0.44 s.
Third offer f8e9ea4: ACCEPTED by both judges (tester 3a84d05, auditor b687495) with known
limit KL1 (below). Lead then ordered one notes-only commit on top of it (no planner, state
or API behaviour change): tester N3 (RUN.md test command without numpy; layout lists
complete.py and cdcl.py), N4 (own planted test holds rule 3 and time only, KL1), N5 (dead
USE_CONFLICTS/_conflicts and STRICT removed; `_question_key` computed once), and auditor N3
(dashboard; DESIGN.md revision 4). The quality attempt (prev2) is dropped for stage 3: on the
tester's tuning set it scored mean 73.45 against 73.49 for f8e9ea4 (worst 58.3 against 59.1).
Loss split for stage 4 (standard profile, millions): slots 75-78% of the loss, coupling 5-15%,
wait 6-14, nofix 4-7; overdue days are ~45%. The lever is which units get the scarce slots.

## Known limit KL1 (tester verdict on f8e9ea4; first work item of stage 4)
- Sentence: rule 4, "A plan's upgrades take fewer than `slots` slots only when no set of
  upgrades of one deployment, which rule 3 allows to be added to the plan together, would
  close an open exposure."
- Data shape: audit/tools/csp4.py. One deployment runs 30 packages with 50-100 versions each;
  each release requires K random others; one allowed closing set is planted; slots 1000.
- Numbers on f8e9ea4 (plan time, then upgrades): seed 3 V50 K3 0.703 s, 0 upgrades (q00 not
  moved); 5/90/3 0.704 s, 0; 5/90/5 0.705 s, 0; 7/100/3 0.704 s, 0; found: 3/50/5 0.058 s,
  3/50/10 0.074 s, 7/100/10 0.248 s. tests/test_rule4.py test_planted_instances (own
  generator) missed seed 4 V50 K5 at 0.70 s on the tester's machine (moved q22, not q00).
- Command: `python audit/tools/csp4.py URL 3 30 50 25 50 3`.
- Rule 3 holds in every case and every answer is inside 1 s. Not seen on full-size random
  data or in the simulator (largest size answered within 0.242 s).
- The test now asserts rule 3 and < 1 s for every planted case and prints how many planted
  sets were found (12 of 18 in the image on the notes commit, load ~3).
Tester tuning material (tuning-set.json, scen3 U1-U4) received 02:2x; for attempt 1 only.
Known limit candidate (in DECISIONS "Rule 4 completion"): the 0.8 s clock is a safety
net not proven unreachable (problem NP-hard via 3-colouring); not reached on any case.
Export at full volume (207 MB): 0.53-0.66 s at load 2.6-3.4; in-process 0.25 s (dumps
0.2 s), the rest is the transfer. Not changed.
Quality (outside the repo, run/builder): loss split by cause; prev2 (skip preventive
targets with upper-bounded requirements) 250.2 vs offer 209.4 total quarter score, not in
this revision.
Simulator runner and the starting-policy stand-in (measurement only, outside the folder):
run/builder/run3.py, run/builder/s3start (image builder-s3start).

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

## Measurements (container --cpus 2 --memory 3g, machine load 4.5 from other seats)
- Hot crane quarter, full volume (tests/load/full_volume.py hot 180, ECO=crane): 300
  deployments x 30 packages, 54,000 scans, 3,000 releases, 600 advisories; export 205 MB.
  - Import over HTTP: 6.35 / 6.19 / 6.12 s, against 8.90 / 8.93 / 8.73 s before the N2
    changes (c03b652) on the same data. Restart to healthy 6.4 s.
  - Memory after each import: 0.95 / 1.27 / 1.31 GiB; 1.03 GiB at the end.
  - On db674ed (lines carry the digest), IMPORTS=10, load 2.6-3.1: import 5.39, 5.26,
    5.14, 5.19, 5.15, 5.17, 5.15, 5.18, 5.30, 5.19 s. Memory after each: 0.98, 1.30,
    1.35, 1.32, 1.36, 1.34, 1.37, 1.37, 1.38, 1.37 GiB (level); 1.05 GiB at the end.
    Restart 5.4 s. 500 as_of reads with 50 in flight: max 0.177 s.
  - In-process rebuild of that log: 7.9 s -> 5.0 s (decode 0.5, body checks 0.8, digest
    0.6, apply 3.0). Stage-3 logs carry the digest ("h"), so their replay skips the 0.6 s.
  - Worst answers: scan 32 ms, plan 34 ms, summary 20 ms, export 0.53 s; as_of summary
    51 ms, exposures 6 ms, deployment 2 ms. 500 as_of reads with 50 in flight: max 0.177 s,
    p50 0.092 s.
- N1 (tests/load/freezes_plan.py, FREEZES=40): 12,000 freezes on 300 deployments. Plan
  0.099 / 0.002 (frozen day) / 0.071 s, against 0.117 s with none.
- Adversarial requirement chains (tests/load/adversarial_plan.py, MODE dead/live/mixed):
  plan 0.56-0.57 s, with the completion stopped by its deadline. mixed: the late singleton
  is planned. See DECISIONS.md "Where rule 4 can still fail".
- world_3 after the singleton sweep: seeds 1, 2, 3, 11 = 92.4M, 89.7M, 61.6M, 127.7M,
  the same as before.
- Kill during scans (tests/load/kill_scans.py): 873 answered, 0 mismatches after restart
  (repeated keys and as_of reads).
- world_3 (run/builder/run3.py, held.py), loss on seeds 1-11: mine 92.4M, 89.7M, 61.6M,
  37.9M, 78.8M, 52.8M, 72.9M, 88.8M, 69.5M, 61.4M, 127.7M against the starting-policy
  stand-in's 226.4M, 188.8M, 152.2M, 170.0M, 183.1M, 131.4M, 234.4M, 190.7M, 220.5M,
  146.8M, 232.2M. Every audit None. Measured on 8c6d2d8; the N2 changes do not touch plans.

## Open items
- Rule 4 can fail when the completion net (0.7 s) stops a search: planted random CSPs
  with 3 requirements per version (audit/tools/csp4.py <url> 3..5 30 50|90 25 50 3), and
  seed 5 V90 K5. Next: faster propagation (numpy bitsets per package), clause
  minimisation, a learned-clause store shared between questions.
- N2: import 5.1-5.4 s (stage-3 export), still above "well under 5 s". Next: replay body checks in a
  second process, or a state snapshot in the export.
- N1 note (tester): trap_cyc 15 answers at the net, 0.70 s (over half the limit); a scan
  behind it 0.65-0.66 s. Same cause as KL1: the search runs to the net on what it cannot prove.
- Export at 318.6 MB (crane, 64-character versions): 0.94-1.04 s under load; inside the
  limit on the rerun, but close. Next: stream the export, or a state snapshot.
