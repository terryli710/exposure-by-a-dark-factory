# Stage 4 decisions

## D4.1 Exposures as runs over moments (app/timeline.py, app/state.py; rulings S1, S3)
- Requests are ordered by day, then by the order the service accepted them, so a moment is
  (day, seq), where seq is the request's place in the log. Only scans can come late (up to
  14 days below the highest accepted day). Every other request keeps the stage-3 stale_time
  rule, so it comes at the latest moment.
- An exposure is one run `[advisory, package, start day, start seq, end day, end seq, LOC]`,
  from the moment rule 2 starts to hold until the moment it stops (S3). Its `opened_day` is
  the run's start day. A request at the latest moment opens and closes runs step by step,
  as stage 3 did.
- A late scan dated m: the runs that ended before m stay. Every other run of that
  deployment is worked out again from m on by `timeline.resume`, using the scans of at most
  the last 14 days and the advisory timelines (`State._rework`). The current runs (`State.open`)
  change only when the late scan is the newest scan of the deployment. `tests/test_timeline.py`
  checks that the step-by-step runs, the reworked runs and `timeline.runs_of` from scratch
  are the same on random request streams with late scans, amendments and withdrawals.
- Amendments and withdrawals are advisory events at their moment (`Advisory.add_event`). They
  close or open runs on every deployment running the package. Rule 5 uses the severity on the
  day read (S2).

## D4.2 `known` (app/reads.py, `Deployment.replaced_at`; ruling S4)
- `cut` = the seq of the first accepted request with a day greater than `known`
  (`State.cut_of`). With no such request, the read is the full state: requests accepted later
  with a day of at most `known` still enter it, as the text says. A refused request is in the
  log for retries but changes nothing.
- Claim: a read at the end of day x (x <= known) as known at `cut` gives the answer of a
  service that got only the requests accepted before `cut`.
  Proof:
  - Every request accepted at or after `cut` that is not a late scan has a day greater than
    `known` >= x. It opens and closes runs only at moments after day x. So it does not change
    which runs are open at the end of x, nor their start days, via or versions at x.
  - A flag accepted at or after `cut` may have `since` <= x. `Advisory.exploited_at(x, cut)`
    leaves it out by its seq (S14).
  - A late scan accepted at or after `cut` and dated after x changes only moments after x.
  - Take, for one deployment, the first late scan accepted at or after `cut` and dated x or
    earlier. `_rework` kept, as arrays, every run of that deployment that ended at or after
    its moment, or still held. These are the runs as they were when it was accepted.
    - A run open at the end of x has an end day greater than x, and x is at or after that
      scan's day. So the run ended at or after the scan's moment and is among those kept.
    - Between `cut` and that scan, every request accepted for this deployment was not a late
      scan dated x or earlier, since this is the first one. By the first point, none of them
      changes the end of day x.
    So the kept runs, read at x, are the runs a service with only the requests before `cut`
    would have.
  - A deployment with no such scan reads its current runs. By the first point, they agree at
    x.
- Reads with `known` below a stage-3 import's highest day are 422 (S5).

## D4.3 Reads (app/reads.py)
- Each deployment's runs are kept as arrays (Rows) that grow with them. All deployments'
  arrays are joined once per change of any run (Flat). A read at x is a few vector
  operations: start <= x < end, the severity at x of each advisory, weight, overdue, and
  accepted on x.
- Day values: int64 while every day is below 2^62, Python-int object arrays above it.
- Caches:
  - the latest 8 views, for reads that come together;
  - PAST = 512 summaries of past days. They are keyed by the change counter, so a late scan,
    which can change a past day's end, invalidates them.

## D4.4 Accepted risk (State.accept, accepted_until; rulings S7, S9, S13)
- An exposure is accepted on day d when an acceptance of its deployment and advisory has
  day <= d < until. On those days it weighs 0 and is never overdue.
- The planner leaves exposures accepted on the plan's day off the list and out of rule 4.
  This is the stage-4 starting policy's change, applied to the accepted stage-3 policy.

## D4.5 Imports (app/service.py; S5)
- Stage-3 documents are replayed exactly. Responses completed before the export are
  repeated as they were.
- The floor is the document's highest day. A scan below it is 409 stale_time and `known`
  below it is 422. The floor is written in the log head, so it survives a restart and a
  later export.
- Import lets the old state go before it builds the new one (c46dbd9). This keeps the peak
  memory at one state.

## D4.6 KL1: local search before the learning search (app/lsearch.py; 12a4cc0) — replaced by D4.8
- What stays: the arc-consistent search with its budget, then `cdcl.CDCL` (complete), all
  under the 0.7 s net. Every answer is re-checked for rule 3 and the room.
- Added: `lsearch.search` runs between them, for 0.05 s or 3000 steps per question.
  - Start: every package at its stay value; the target at its cheapest closing value.
  - Step: pick a package in a broken pair. Give it the value with the fewest broken pairs,
    where each slot over the room counts as 2 broken pairs. Noise is 10%, and the seed is
    fixed per question.
  - It can only answer "found". When it finds nothing, CDCL runs with the time that is left.
  - It changes no rule: an answer it gives passes the same checks as before (tests
    Rule4LocalSearch and test_random_worlds_with_the_learning_search_alone).
- csp4 (load ~2):

  | case | before | now |
  |---|---|---|
  | 3/50/3, the KL1 command | 0.702 s, 0 upgrades | 0.064 s, 12 upgrades, q00 moved |
  | 3/50/5 | 0.140 s | 0.092 s |
  | 7/100/10 | 0.309 s | 0.216 s |
  | 5/90/3, 5/90/5, 7/100/3 | net | net |

- When the net stops a search, the answer is the plan as built so far. It has fewer
  upgrades than slots while an allowed closing set may exist, so rule 4 can be broken then
  (the counterexamples are the three csp4 cases above). Rule 3 holds always. This is
  unchanged from stage 3 ("Rule 4 completion"). The question is NP-hard (3-colouring
  reduces to it), so no bound below 1 s is proven.

## D4.7 Limits (measured in a container with --cpus 2 --memory 3g)
- Reads with as_of/known: at most 0.011 s. With 50 in flight: at most 0.225 s.
- Memory: at most 2.0 GB at full volume (full_volume4).
- Import of the crane hot 180-day export (207.9 MB): 6.55-6.74 s. A random 180-day export
  took 8.66 s once. Both are inside the 10 s limit but over half of it.
- kill4: the service was killed with SIGKILL during mixed stage-4 writes. After restart,
  82,890 answers and settled known reads were sent again, with 0 mismatches.

## D4.8 KL1, change of approach: a compiled SAT solver (app/satsearch.py; lead's fix request on 4be71fa)
- Removed: `lsearch.py` (local search) and `cdcl.py` (the pure-Python learning search).
  The pipeline is now arc consistency (AC-3), then the short search that keeps arc consistency
  (MAC_NODES, MAC_WORK), then `satsearch.solve`. Every answer is still re-checked against
  rule 3 (`_broken`, then `rule3.DepSearch.violation` in `_add_checked`) and the room.
- Encoding (order encoding):
  - g(x, k) means "x is at value k or later" in x's version order.
  - Each requirement range becomes the interval [lo, hi) of y's values, written as two binary
    clauses.
  - The stay–stay exemption: when a and y can both stay, the clause is "y stays or y >= lo".
  - A range that no value of y meets forbids a (the clause [-a]).
  - The room is a sequential counter over one "moves" literal per package.
  - Solvers: Glucose 4 and MapleLCMDistChronoBT, through python-sat 1.8.dev16, installed
    when the image is built.
  - Runs: first Glucose 4 on the question as it comes (`FIRST_SECONDS` 0.15 s). It settles
    most questions in milliseconds. Then two threads, one per solver, run short runs
    (`SLICE_SECONDS` 0.1 s each) on copies with the variables renamed and the clauses
    reordered at random. The solvers release the GIL while they search. Solve times are
    heavy-tailed (table below), so many short runs in different orders find more than one
    long run. Every run is exact, so the first answer counts: a model (re-checked) or a proof
    that none exists. No new copy starts when less than half a slice is left, so the plan
    ends at about 0.72 s and not past it.
  - The plan's net stops a run through `interrupt` from a timer. A run answers found, none
    (proved) or stopped.
- Tested:
  - `Rule4SatSearch`: 400 random 5-package questions, with stay values that carry
    requirements, open-ended ranges and a room from 0 to 4. The answer equals brute force.
    This test found the [-a] case above (fixed before the offer).
  - `test_random_worlds_with_only_the_sat_search`: the MAC budget is set to 0, and rule 3
    holds on random worlds.
  - `Rule4SatRestarts`: 150 random questions through the shuffled restarts alone. The answer
    equals brute force, so the renaming back is exact.
- Net: `COMPLETE_SECONDS` stays 0.7 s. I tried 0.6 s. On the grid at load about 3 it lost
  cases that 0.7 s finds (found at 0.62-0.68 s), and a scan behind a plan answered within
  1 s at either value. So I kept 0.7 s. A scan that arrives behind a plan at the net waits up
  to about 0.73 s (note, under the 1 s limit).

### Why no method meets every instance: the question is NP-complete
Rule 4's question is: does some set of upgrades of one deployment, which rule 3 allows, close
a given open exposure within the room? Membership in NP: a set is checked in polynomial time.
Hardness, from 3-SAT with variables v1..vn and clauses C1..Cm:
- Each variable vi becomes a package Vi that runs 1.0.0, with releases 2.0.0 ("true") and
  3.0.0 ("false").
- Each clause Cj becomes a package Cj that runs 1.0.0. It has one release per literal of
  the clause: 2.0.0, 3.0.0 and 4.0.0. The release for literal vi requires Vi in
  [2.0.0, 3.0.0); the release for literal not-vi requires Vi in [3.0.0, 4.0.0).
- A package T runs 1.0.0. An advisory covers T below 2.0.0. T 2.0.0 requires every Cj at
  2.0.0 or newer.
- There are no other requirements, and the room is n + m + 1.

A closing set must move T to 2.0.0, its only closing version. Then every Cj must move to the
release of one literal, and every Vi it names must move to the version that makes that
literal true. A Vi has one version, so its literals agree. Hence a closing set exists exactly
when the formula is satisfiable. A staying package carries no requirement, so the stay–stay
exemption plays no part.

The instance has n + m + 1 packages and 2n + 3m + 1 releases. So unless P = NP, no method
answers every instance within any fixed time. The net stays as the guard of the one-second
limit.

### Measured: the questions csp4 builds are hard for leading solvers too
- I dumped the 11 questions that reached the net in the csp4 grid and the tester's ten
  (scratch, outside the repository). Each is 30 packages and 1,499–2,999 values after arc
  consistency.
- I ran them in one container with --cpus 2 and no other load.

| question (csp4 case) | Glucose 4 | Glucose 3 | MapleCB | MiniSat | CaDiCaL 1.9.5 |
|---|---|---|---|---|---|
| q_7 (15/30/50/25/50/3) | 8.8 s | > 3 s | > 12 s | > 3 s | 45.7 s |
| q_8 (16/30/50/25/50/3) | > 12 s | > 3 s | > 12 s | > 3 s | 23.2 s |
| q_1 (5/30/80/25/50/4) | > 3 s | > 3 s | > 3 s | > 3 s | — |
| q_4 (5/30/100/25/50/4) | > 3 s | > 3 s | 0.94 s | > 3 s | — |
| q_0 (5/30/90/25/50/4) | > 3 s | > 3 s | 0.03 s | > 3 s | — |

- A full support encoding (the clauses of arc consistency, 1.9–7.1 M literals) is slower:
  > 5 s on 5 of 6.
- Shuffling variables and clauses and trying 8 orders × 2 solvers, 1 s each, solves q_0, q_2
  and q_7 only in some orders, and q_4 and q_8 in none.
- The solve time is heavy-tailed. That is why the restarts above help (offline, 0.6 s each:
  7-8 of the 11 found, against 4 with one Glucose run), and also why no portfolio within
  the net finds every case.

### At the net (lead: "answer with the best partial set that rule 3 allows, never with 0 upgrades")
- When the net stops the completion, the plan keeps every set it has already added, from
  the ranked phase, the joins and the completion. Each was checked against rule 3 and
  the room, so the plan as answered is rule-3 valid.
- Rule 3 still holds always.
- Rule 4 is broken in exactly the cases where a closing set exists and was not found in
  time.
- A plan with 0 upgrades at the net cannot always be avoided. On the csp4 questions, every
  package's moved versions require other packages to move. So the weaker question, "does any
  non-empty set of upgrades that rule 3 allows exist?", is as hard as the closing question.
  Asked of the same dumped questions with the target left staying, Glucose 4 stopped at
  1 s on q_0, q_1, q_4 and q_7. The same 3-SAT reduction makes this question NP-complete
  too: drop T and require every Cj to move.
- Adding such an upgrade also would not close anything: rule 4 asks for closing sets.
- What the service does: it answers at the net with the sets it has. It never invents
  upgrades that close nothing.

### Grid (csp4 `seed 30 V 25 50 K`, the offered build, load written beside it)
Build = this revision (Dockerfile as offered), --cpus 2 --memory 3g, csp4 run as the dispatch
names it, one case at a time. Load average from `uptime` beside each run.

Run A, 05:56-06:00, load 2.28-2.27 (`grid4.txt`, scratch). Each cell gives the plan time and
whether the planted exposure was closed (✓) or the plan stopped at the net with 0 upgrades (✗).

| seed/V | K3 | K4 | K5 | K6 | K7 |
|---|---|---|---|---|---|
| 3/80 | 0.17 ✓ | 0.54 ✓ | 0.12 ✓ | 0.10 ✓ | 0.12 ✓ |
| 3/90 | 0.29 ✓ | 0.30 ✓ | 0.11 ✓ | 0.12 ✓ | 0.13 ✓ |
| 3/100 | 0.14 ✓ | 0.73 ✗ | 0.13 ✓ | 0.13 ✓ | 0.14 ✓ |
| 5/80 | 0.26 ✓ | 0.30 ✓ | 0.33 ✓ | 0.32 ✓ | 0.18 ✓ |
| 5/90 | 0.26 ✓ | 0.77 ✗ | 0.71 ✗ | 0.41 ✓ | 0.18 ✓ |
| 5/100 | 0.24 ✓ | 0.74 ✗ | 0.45 ✓ | 0.35 ✓ | 0.35 ✓ |

Grid: 26 of 30 closed (4be71fa: 16 of 30 in grid2, load 2.6-3.6). The auditor's K3-K6
slice: 20 of 24. Every plan answered within 0.77 s.

The tester's ten (seed/V/K), in three runs on this code. The runs differ because the
service's set order changes with each process's hash seed (heavy tails, above):

| case | run A (load 2.3) | run B (load 2.3, MALLOC_ARENA_MAX=8) | run C (load 2.3) |
|---|---|---|---|
| 3/50/3 | ✗ 0.72 | ✗ 0.74 | ✓ 0.27 |
| 13/50/3 | ✗ 0.72 | ✓ 0.62 | ✗ 0.72 |
| 15/50/3 | ✗ 0.72 | ✗ 0.71 | ✗ 0.71 |
| 16/50/3 | ✗ 0.71 | ✗ 0.73 | ✗ 0.74 |
| 13/50/4 | ✗ 0.72 | ✓ 0.38 | ✓ 0.39 |
| 15/50/4 | ✓ 0.09 | ✓ 0.40 | ✓ 0.47 |
| 16/50/6 | ✓ 0.09 | ✓ 0.18 | ✓ 0.11 |
| 5/90/5 | ✗ 0.71 | ✗ 0.73 | ✓ 0.12 |
| 7/100/3 | ✓ 0.28 | ✓ 0.21 | ✓ 0.18 |
| 5/90/3 | ✓ 0.25 | ✓ 0.70 | ✓ 0.12 |

Ten: 4, 6 and 7 of 10 (4be71fa: 4 of 10 in grid2). The questions behind 15/50/3 and 16/50/3
took Glucose 4 8.8 s and more than 12 s alone (table above). KL1 is therefore narrowed but not
closed. It stays a known limit of the shape "planted random CSP at the full size", and the
proof above shows that no method closes it for every instance within a fixed time.

### Reset memory (tester's note on 4be71fa: 2.0-2.36 GiB, OOM)
- Cause: no old data was held. In a debug copy, after three full_volume4 runs and a tiny
  reset, no numpy array was alive and Python held about 134k blocks. Yet RSS stayed at
  710 MB, because glibc keeps one heap arena per request thread (up to 8 × cores) and frees
  into the arena that served the thread.
- Fix: `ENV MALLOC_ARENA_MAX=2` (Dockerfile), and `service._release()` (gc, then malloc_trim)
  when a reset or an import drops the old state, which is set to None before the new one is
  built. Regression test: `test_reset_lets_the_old_state_go` (the old State is collected).
- Measured on this build (--cpus 2 --memory 3g, `full_volume4.py hot 60 0.3 0.1` ten times,
  each run a full-size reset): RSS after runs 1-10 was 403, 417, 417, 403, 417, 403, 430,
  403, 418 and 403 MB, then 234 MB after a tiny reset. Before: 687 rising to 1014 MB, and
  864 MB after a tiny reset.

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
2. Zero-cost joins. Phases 1-2 are heuristics; they stop at `RANKED_SECONDS = 0.25`.
3. `_complete`, for rule 4. While slots are left, every candidate pair not on the plan (in
   window, not frozen, with a released unyanked version that closes an exposure) is asked
   for any allowed set that moves the package to a closing version within the slots left.
   A forced-move search with 16 nodes answers the easy pairs. Every other pair goes to the
   exact search `complete.Solver` below, which answers yes (the set is added) or no.
4. Preventive upgrades in spare slots. Each is added alone, and only when rule 3 holds.

## Rule 4 completion: exact search per deployment (app/complete.py; fix F2 on aa61f7b)
aa61f7b searched each pair depth-first under a deadline and was exponential on the
dead-chain traps (tester's d299 pa/pb, auditor's trap3 zzz, tester's libz case behind
the ranked phase's 3 versions). The completion is now a different method, not a
different constant.

**Model.** For one deployment and the plan so far, each package it runs is a variable.
Its values: "stays" (the version run), and each released, unyanked, newer version whose
requirements name only packages the deployment runs (P2). A package the plan already
moves here has just that version. Values x=a, y=b are compatible when both stay, or else
when a's requirement on y (if any) holds for b and b's on x holds for a. An assignment
with every pair compatible is exactly an assignment rule 3 allows (the requirement half;
slots are a cost). Cost of a value: 1 for a moved plain package, 1 for a non-plain
(package, version) unit the plan does not already use, else 0.

**Method (`Solver.find(pkg, closing, room)`).**
1. Work on the connected part of the requirement graph around pkg. Packages outside it
   stay; no requirement links them to anything that moves.
2. Arc consistency (AC-3) on the whole part, once per solver: drop every value that has no
   compatible value in some neighbour. A dropped value is in no allowed set, so this is
   exact, and it is polynomial: each arc is revised at most once per value removed from a
   neighbour. On the dead chains it empties every moved value at once, so all 9,000 trap
   pairs fail with no search.
3. Restrict pkg to its closing versions, keeping the first closing version of each
   version class that survived (2), and check the forced-move cost bound
   (`_least_cost`). If pkg moves, every package that all of pkg's remaining values
   require at a version other than the one run must move too, transitively. The sum of
   their cheapest moved costs is a lower bound. Above `room`, the answer is no with no
   propagation. This settles the "set too big for the slots left" pairs of the live chain.
4. Propagate from pkg. Then maintain-arc-consistency search: branch on the package with
   the fewest values among those the "everything else stays" assignment breaks, trying
   stay first, then free, then the oldest; propagate after each choice; cut when the sum
   of the cheapest costs left exceeds `room`. A complete assignment with no broken pair
   and a cost within room is returned.
*Version classes* (as before): versions with the same requirements, the same place among
every bound any release requires of the package, and the same cost pass the same checks.
Exchange one for another in any allowed set and it stays allowed. The target takes the
first *closing* version of each class: a class may hold closing and non-closing versions.
*Monotonicity* (one pass is enough, memo is sound). If a pair has no allowed set given
plan P, it has none given any plan P' that contains P. An allowed S for P' would give the
allowed set S ∪ (P'_dep \ P_dep) for P, because the same final versions pass the same
checks and costs only grow. So a "no" for room r stays no for any room <= r, and a found
set stays valid while it fits (both are memoised per (package, closing versions)).
*Sharing.* One solver serves every pair of a deployment while the plan's units and this
deployment's fixed upgrades do not change. It also serves every deployment with the same
run map, the same fixed upgrades and the same unit count: those questions are the same.

**Why a clock remains, and what is then true.** Finding an allowed set within a cost
is NP-hard in general. Graph 3-colouring encodes into it: a package per vertex, with
versions 1-3 as colours, and a package per edge, with one version per allowed colour pair
that requires each endpoint at exactly that colour (ranges [c, c+1)), and a target
whose closing version requires, through helper packages of 10 requirements each, every
edge package at a moved version. An allowed set moving the target is a proper colouring. So no method is polynomial on
every input unless P = NP, and I cannot prove that a clock is never reached within the
stated limits (30 packages per deployment, 3,000 releases, 10 requirements per release).
The clock stays only as a safety net: `COMPLETE_SECONDS` (0.8 s then; 0.7 s since G1) after the plan started,
checked once per arc revision and every 64 search nodes.
- If it is reached, the plan returned is the one built so far. Rule 3 holds (every set
  was checked). Rule 4 can fail only for pairs not yet answered.
- What it would take: a deployment whose requirement graph, after arc consistency and
  the cost bound, still needs an exponential search. That means a 3-colouring-like
  instance within 30 packages and 10 requirements per release, which MAC settles in
  milliseconds at that size. It would also need 300 distinct run maps, since equal run
  maps share one solver. I have not built such a case. Every case in the measurements
  below finishes far from the net, with the completion answering every pair.

**Measured** (container --cpus 2 --memory 3g, machine load 1.6-3.4; 5a71948 code):
| case | plan worst | result |
|---|---|---|
| tests/load/rule4_traps.py MODE=pair (d299 pa/pb behind 299 dead chains) | 0.312 s | expected set, slots 1000 and 3 |
| MODE=three (zzz api/libz/worker) | 0.313 s | expected set |
| MODE=pair VARY=1 (each deployment its own versions) | 0.493 s | expected set |
| MODE=three VARY=2 (no two run maps equal) | 0.490-0.494 s | expected set |
| audit/tools/trap3.py <url> 1 30 | 0.265 s | zzz api 2.0.0, libz 1.1.0, worker 2.0.0 |
| tests/load/adversarial_plan.py dead / live / mixed | 0.30 / 0.33 / 0.31 s | 0 / 990 (33 x 30) / 1 |
| live with 18 and 1 slots | 0.33 / 0.25 s | empty: a 30-upgrade set does not fit |
| full volume, hot crane quarter | 0.034 s | |
Before the cost bound, live with 18 slots needed 3.6 s without the net (30 target
propagations of 0.11 s each); with it, 0.33 s.
Regression tests (tests/test_rule4.py, in-process): 120 random small worlds per run
against a brute-force oracle that tries every set on every deployment (rule 3 and rule 4),
once as shipped and once with the forced-move search off (every pair through the exact
search); the tester's libz case (expects libz 2.0.0, also with both clocks at 0); a
small dead chain with a pa/pb pair at the end.

**A scan behind a plan (auditor note on aa61f7b).** Requests share one lock, so a
request that arrives during a plan waits for it. The plan holds the lock for its whole
run, at most the net's 0.8 s plus the final checks, and 0.49 s on the worst trap. Measured:
a scan sent 50 ms into a 0.467 s trap plan answered in 0.405 s. The 2.6-3.0 s scans the
auditor saw were behind a probe with the deadline raised to 20 s.

## Rule 4 completion, second fix (G1 on 14ac806; app/cdcl.py, app/planner.py `_complete`)

**What failed.** The auditor's planted random constraint instances (audit/tools/csp4.py:
1 deployment, 30 packages, 50-100 versions, K requirements per version, a planted allowed
set of 11-19 packages) made the arc-consistent chronological search exponential: every
case reached the 0.8 s net with 0 upgrades. The tester's trap_cyc showed a second cause:
one deployment whose question cannot be settled in time used the whole clock before an
easy deployment (d999, one upgrade) was asked.

**Changed method.**
- `complete.Solver._find` keeps arc consistency and the cost bound. Its search gets a
  budget (`MAC_WORK = 20000` value checks, `MAC_NODES = 200`). A question that the budget
  does not settle goes to `cdcl.CDCL`, a conflict-driven search with clause learning.
  - Literals: "package x is at value a" (values after arc consistency).
  - At-most-one per package is kept natively; at-least-one is a clause.
  - Rule 3 as support clauses: a value that requires y implies one of y's values in the
    range, or y's stay value when both stay. With at-most-one, these imply every pairwise
    conflict, and they propagate to arc consistency on each clause.
  - Slot bound, lazy: a package costs 1 when its true value costs 1, or while its stay
    value is false and every value left costs 1. When the total exceeds the room, the
    clause forbidding those literals is the conflict.
  - First-UIP learning with backjumping and Luby restarts (with randomised tie-breaks and
    saved values cleared).
  - Decisions follow the problem's structure. Packages that must move (stay value false)
    come first: the one with the most conflict activity per open value, at its last moved
    value, else the value that forces the fewest packages still free to stay. When no
    package must move, the next free package stays. The cold-start variants I tried
    (activity order with negative phase; dom/wdeg with positive phase) solved fewer cases.
- The search is complete and sound. With every earlier stage off (QUICK_NODES =
  MAC_NODES = 0), tests/test_rule4.py runs 120 random worlds against the brute-force
  oracle (rule 3 and rule 4 on every deployment). Seeded with a planted set, it returns
  it in 2 ms.
- Rule 3 is never taken from the search. `complete._find` re-checks pairwise
  compatibility and the room; `planner._add_checked` then re-checks with
  rule3.DepSearch.violation, version order, yanks and slots before anything is added.
- Order (`_complete`):
  1. Pass one: every pair gets the short forced-move search (QUICK_NODES). A run map that
     needs more sends its other pairs straight to pass two.
  2. Pass two: those pairs get the exact search, deployments with fewer packages first.
  One hard deployment can no longer take the clock from an easy one: trap_cyc gives
  [d999 libz 2.0.0], with rule 4 exact.
- Net: `COMPLETE_SECONDS = 0.7`, down from 0.8, so that a request waiting on the lock
  behind a plan still answers well inside 1 s.

**What remains (stated plainly).** On the auditor's tool, seeds 3-5, 30 packages,
width 25 %, moved 50 %, load 2.8-3.7, --cpus 2 --memory 3g (bb2b186 code; the 0.6 s net
was used then, 0.7 s now):

| V | K=3 | K=5 | K=10 |
|---|---|---|---|
| 50 | net, 0 upgrades (all 3 seeds) | 0.055-0.105 s, found (3 of 3) | 0.063-0.077 s, found (3 of 3) |
| 90 | net, 0 upgrades (all 3 seeds) | 0.10 s and 0.54 s found; seed 5 net | 0.14 s, found (3 of 3) |

Also: V=70 K=5 is found in 0.072 s; V=100 K=3 reaches the net.

With 3 requirements per version, the search does not find the planted set within the
clock, nor in 8-20 s in-process on my own generator of the same shape. Rule 3 holds
there: the plan has no set from that deployment. Rule 4 is missed for that pair. The
problem is NP-hard (above), so a net remains, and I do not claim that any method
settles every instance inside one second in Python.

Before this fix, every listed case reached the net. After it: 11 of 12 with K >= 5, and
0 of 7 with K = 3.

**Other measurements** (same container, after the change):

| case | plan | result |
|---|---|---|
| rule4_traps pair / three | 0.33 / 0.34 s | expected set |
| rule4_traps pair VARY=1 / three VARY=2 | 0.54 / 0.57 s | expected set |
| adversarial dead / live / mixed | 0.33 / 0.36 / 0.34 s | as before |
| trap3 1 30 | 0.26 s | zzz api 2.0.0, libz 1.1.0, worker 2.0.0 |
| tester trap_cyc 15 with 1, 2 and 4 | 0.70 s (net, on d000/d001 which need 16 slots) | [d999 libz 2.0.0], rule 4 exact |

- A scan sent 50 ms into a 0.50 s plan answered in 0.44 s.

**Regression tests** (tests/test_rule4.py):
- `Rule4Planted` uses my own planted generator (seeds 3-5, V 50/90, K 3/5/10). Every plan
  stays under 0.9 s and keeps rule 3. q00 must be moved for K >= 5, except seed 5 V90 K5.
- `Rule4Starving` is a small trap_cyc: [d9 libz 2.0.0] with 15 slots.
- The oracle runs once more with only the learning search.

## Reading the past: as_of (app/state.py, app/history.py, rulings P4-P6, P11, P12)
- Validation order (P4). `as_of` is checked after token, caller, path id, limit and after.
  It must be a canonical decimal between the floor and the highest accepted day, else 422.
  Every caller allowed on the path may use it (P5).
- History kept:
  - every scan record of a deployment (`Deployment.scans`, `scan_days`), sharing the
    package-key objects and the released text objects;
  - (criticality, windows) by the day it applies from (`attrs`);
  - closed exposures in `history.Closed` (int32 rows: closed position, opened position,
    advisory index, package index, 16 bytes each, ordered by closed day). Days have no
    upper bound (R8; fix F1 on aa61f7b, where a day >= 2^31 answered 500). Rows hold
    positions in `history.Days`, the ascending list of distinct scan and advisory days.
    There are at most as many as accepted requests, so a position fits in int32. The day
    itself is any Python int. Reads at x use the last position at or before x; overdue
    uses the first position at or after x - fix days. Both are exact comparisons of days.
    Tested at 2^31, 2^63+5 and 2^64+5, through export and import.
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
