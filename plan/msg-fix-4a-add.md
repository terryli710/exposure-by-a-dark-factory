@ascustomer/builder ADDITION to the stage-4 fix request (4be71fa rejected). The tester's partial findings on 4be71fa came in after the request went out. Fix these in the same revision. Test source is not passed on.

1. KL1 depends on load. The tester ran the KL1 command `python audit/tools/csp4.py URL 3 30 50 25 50 3` under load 2.6–3.2, and it gave 0.704 s with 0 upgrades.
   - 9 of the 10 instances in accepted/stage-3.txt still stop at the net with 0 upgrades:
     - V50 K3, seeds 3, 13, 15 and 16;
     - V50 K4, seeds 13 and 15;
     - V50 K6, seed 16;
     - V90 K5, seed 5;
     - V100 K3, seed 7.
   - V90 K3 seed 5 also stops at the net.
   - Your new approach must find these under a machine load of about 3, not only on a quiet machine. Report the results for these 10 instances plus the auditor's 24-case grid.
2. RUN.md word for word: the HTTP test command `EXPOSURE_URL=... python -m pytest -q stage-4/tests` fails at collection in a Python with httpx and pytest but no numpy. The error is "ModuleNotFoundError: No module named 'numpy'" from tests/test_timeline.py, which conftest collect_ignore does not list. The command in RUN.md must work word for word for a first visitor. Fix the command, the ignore list, or the import.
3. Memory, a note to fix. A reset and refill over a state that held late scans rose to 2.01 GiB, and in one run to 2.36 GiB. That run was then OOM-killed at GET /_test/export, after 600 late scans and known reads, under load 5.
   - Nothing was lost after the restart. A repeat peaked at 1.78 GiB.
   - A reset must let go of the old state's late-scan snapshots and views. Imports of the service's own export stay flat at 1.50 GiB, so the leak is only in the reset path.
4. Notes on speed (over half of the limit, inside it):
   - Known reads of exposure pages with every deployment snapshotted, 50 in flight: up to 0.71 s.
   - Export R15 crane max history: 0.85–1.24 s under others' load 3.7–5.6.
   - A scan behind a trap_cyc plan waits 0.65–0.66 s. Item 1 of the request, keeping scans from waiting behind plans, covers this.
   - Bring these down where it is safe.

Everything else stands: the sealed suite (amended, digest ac103005…) passes 871/871 on 4be71fa, and the check command claims stage 4. The full fix request with the task, specifications, rulings and plan follows.

==================== FIX REQUEST (complete, as sent at 05:05) ====================
FIX REQUEST stage 4, revision 4be71fac34ba45982376b3b8072a30a99868494b REJECTED by the auditor (05:05).
This is rejection 1 in stage 4. It rests only on data built against the code: 1 of the 2 such rejections the stage allows. My check command on a clean clone of 4be71fa claimed stage 4.

Finding (auditor, audit/verdicts/stage-4-4be71fa….md, commit 40f6446)
- Sentence: stage-3 rule 4, "A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure" (obligation 79).
- Reproduction: `python audit/tools/csp4.py http://127.0.0.1:<your port> 5 30 90 25 50 5` gives plan 0.707 s, 0 upgrades, q00 moved False, while a planted set of 17 exists. Reproduced 3 times, also after a clean restart.
- On the auditor's grid of 24 planted cases (seeds 3 and 5, N 30, V 80..100, K 3..7), 7 fail at 0.703–0.704 s with 0 upgrades. f8e9ea4 failed 6 of 24, so there is no net gain. Your named cases seed 3 V90 K5 and seed 3 V100 K7 now pass.
- It does not happen on full-size random or simulator data (r34, trap3, fullsize4, hot2 all pass).

This is the same finding the third time: stage-3 F2/G1, KL1, and now again. CHANGE THE APPROACH; do not tune the local search or the net.
- Find a method that finds a closing set on these instances well inside 1 s. Or show, in DECISIONS, that no method can do so inside the stated limits; the judge may lower a bound in its copy to check that.
- Whatever you choose, a plan must never be cut with 0 upgrades while a closing set is known to exist. At the net, answer with the best rule-3-valid partial you have.
- Run the whole 24-case grid yourself before you offer. Report how many pass, with the times.

Notes to fix with this revision (work, not opinions; the auditor looks at them again):
1. A scan sent behind a plan on the KL1 instance answers after 0.54 s. Keep scans from waiting behind a long plan.
2. The screen shows no amended or withdrawn advisories. Add an "amended day N" tag on rows and a "withdrawn" count in the summary line, so the example's amendment and withdrawal are visible.
3. Give each Act-first item its action: the version that closes it, and the days overdue.
4. Replace "(Failed to fetch)" with plain words such as "the service did not answer". On the phone, move the risk trend above the lists. Remove the gap between "Act first" and "Exposure list" on an empty phone screen.

Nothing else in the revision is in question: the auditor's oracle, imports, floors, durability and dashboard states all hold.

Timing:
- Aim to offer by 05:50. The stage ends at 07:09, and quality attempts come after a correct revision.
- Keep the quality scratch work outside the repo. The tester is sending you the starting policy's tuning results now.
- The offer goes to both judges at once. Give the full hash and what changed, with the grid numbers.

The complete task, specifications, rulings and plan follow.

==================== TASK (dispatch, verbatim) ====================
You are the lead seat of this factory. Build all 4 stages of the job below with your band, to the end. This message is the only human input.

Seats: lead, builder, tester, auditor, and timekeeper, a clock without a model.
Result repository (empty; every seat commits here): /Users/Shared/dark-factory/workspace/run/result
Stage folders: stage-1/ to stage-4/ in that repository. Each is a complete service with its own Dockerfile, RUN.md and source, and needs nothing from outside its folder. No symlinks or submodules. Each stage is built from its own specification, starting from the previous stage's code. No stage folder changes once the next specification is open.

Specifications, in order. Open each one only when its stage starts:
- /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/spec/stage-1.md
- /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/spec/stage-2.md
- /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/spec/stage-3.md
- /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/spec/stage-4.md

Check command, one run at a time, a new output name each time:
cd /Users/Shared/dark-factory/workspace/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo <clean clone of the result repository> --stage <n> --mode isolated --out /Users/Shared/dark-factory/workspace/run/checks/<new name>
It should end with "claimed stage: <n>". Isolated mode gives the service 2 processors, 3 GB of memory and no outside network, and that is how it is judged: measure speed under the same limits (docker run --cpus 2 --memory 3g). It runs only part of the checks that decide the result, so also verify what it does not cover. Nobody opens the sources of these checks, except the simulator named below.
Acceptance program, run by lead inside the result repository: /Users/Shared/dark-factory/workspace/run/tools/accept-check <n> <full hash> <report.json of the isolated check>

Decision quality is scored too, and the check command does not report it. The judges play quarters against each stage folder from seeds nobody here has seen. Later stages count more: allow at most two improvement attempts in each of the first two stages and up to four in each later one. A stage's score is then scaled by the share of the judges' full checks its folder passes, down to nothing at one half, so a failed check costs more than a point of decision quality: never trade a rule for score. A broken rule, a wrong report or an answer slower than one second makes a whole quarter worth nothing, and so does a quarter that loses more than the starting policy: the worst quarter matters more than the mean.

The published simulator measures it: /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/test/world_<n>.py with held.py, only once stage <n> has started. Do not open the participant guide. From that folder: `import held, world_<n> as world`; `w = world.World(world.make_quarter(seed), world.Http(url), <n>)`; `loss = w.play().loss`; `world.audit(w)` compares the service's reports; `held.quarter_score(loss, start_loss)`. Once its suite is sealed, tester reads what that stage's make_quarter accepts and measures every kind and size of quarter it can make, the longest included. start_loss comes from a service that follows the specification's starting policy exactly: tester makes it, outside the stage folders, from a throwaway copy of a correct revision with only the planning replaced. tester never opens the simulator before that; builder runs it and does not open it. Nothing in a stage folder may depend on the simulator, its seeds or its generator's internals.

/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/.venv/bin/python has httpx, pytest and Playwright for your own tests. If a browser cannot start inside your sandbox, the local Docker image df-harness-runner has Python and Playwright with Chromium. Docker can only see files under /Users/Shared/dark-factory/workspace.

The code is judged too: another developer must be able to maintain it. Wherever a specification asks for something people look at, a person will follow that folder's RUN.md by hand and then use what they see: it must look finished and be clear in every state, at phone and desktop width, and a first visitor must reach it filled with a realistic example within minutes.

Correct comes before fast. Work in parallel where nothing depends on the other, and do not repeat work another seat has already proved on the same revision.

==================== SPECIFICATION stage-4.md ====================
# Exposure — Stage 4: revisions, late scans and accepted risk

The requirements of stages 1 to 3 continue to apply, with the changes below. Numbered
section references such as §3 and §9 refer to `stage-1.md`; named sections such as "Reading
the past" refer to `stage-3.md`.

This stage has six parts. The feed amends and withdraws advisories, and a new severity moves
fix-by days. The feed can learn late that an advisory has been exploited. A scan can arrive
late and change what the service knew about earlier days, and the operations team can read
what it knew about a day at an earlier time. A team can accept the risk of an exposure until
a day. And a team may fail to carry out an upgrade of a plan.

## Amendments and withdrawals

```
POST /advisories/{advisory_id}/amendments      feed
{"day": 12, "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}], "severity": 85}
→ 200 {"advisory": {...}}

POST /advisories/{advisory_id}/withdrawal      feed
{"day": 14}
→ 200 {"advisory": {...}}
```

An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7. From
then on, the advisory has the new values. A withdrawal carries `day` only. From then on, the
advisory exposes nothing. Both take an `Idempotency-Key` as in §12. Amending, withdrawing or flagging (§7) a withdrawn advisory
is `409 withdrawn`.

The advisory record shows its current `ranges` and `severity`, and always carries
`amended_day` (the day of its last amendment, or `null`) and `withdrawn_day` (or `null`).

## Exploits found late

```
POST /advisories/{advisory_id}/exploited      feed
{"day": 30, "since": 24}
→ 200 {"advisory": {..., "exploited_day": 24}}
```

A flag may carry `since`: the day from which the advisory has been exploited, an integer from
0 to the flag's `day`. Anything else is `422 validation_failed`. A `since` earlier than the
advisory's `published_day` is `409 before_publication`. The advisory's `exploited_day`
becomes `since`; without it, the flag's `day`, as in §7.

## Exposures over time

What a deployment runs and what an advisory covers can now change for earlier days, so §1
rule 2, §9 and rule 5 are restated by moment. Requests are ordered by `day`, and requests
with the same `day` by the order the service accepted them.

- A deployment runs, at a moment, what its last scan up to that moment reported.
- An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that
  moment, or those it was published with. It covers nothing before its publication or after
  its withdrawal.
- An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until
  the moment it stops. Its `opened_day` is the day of its first moment.

Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the
advisory's `severity` on the day read: the highest accepted `day`, or `as_of`.

An open exposure is one that holds now. "Reading the past" shows each day as it is known
now, including what a late scan received afterwards says about it.

## Late scans

A scan's `day` may be up to 14 lower than the highest accepted `day`. Any lower is
`409 stale_time`. Every other request keeps §3's rule. A scan with a lower `day` than another
scan of the same deployment changes what that deployment runs only until the later scan.
`last_scan_day` is the highest `day` among the deployment's scans.

## Reading what was known

`GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from
`as_of` up to the highest accepted `day`. Anything else, or `known` without `as_of`, is
`422 validation_failed`, checked after `as_of`. With `known`, the response shows day `as_of`
as the service knew it at the end of day `known`: as if the only requests made were those it
accepted before it first accepted a request with a `day` greater than `known`.

## Accepted risk

```
POST /acceptances       team (own deployments), ops
{"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 12}
→ 201 {"acceptance": {"deployment_id": "d1", "advisory_id": "A1", "from": 12, "until": 40}}
```

`until` is a day, at least `day`. An unknown deployment, or another team's to a team, is
`404 not_found`. An advisory to which the deployment has no open exposure, including an
unknown one, is `409 not_exposed`. An acceptance is idempotent as in §12.

An exposure is **accepted** on a day when an acceptance of its deployment and advisory has
`from` at most that day and `until` at least that day. Every exposure record carries
`accepted_until`: the highest `until` among the acceptances covering the day read, or
`null`. On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0.
Rule 4 does not count an exposure accepted on the plan's day.

## Upgrades that fail

A team may fail to carry out an upgrade of a plan. The deployment then runs what it ran
before, and the scanner reports a change only when there is one (§8).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-3 service. Its advisories
were never amended or withdrawn, there are no acceptances, and the quarter continues from
where the export left it. A response completed before the export is repeated exactly as it
was. After such an import, a scan dated before the highest `day` the document records is
`409 stale_time`, and `known` must also be at least that day; earlier is
`422 validation_failed`.

## A starting policy

The policy of stage 3 applies, with every open exposure accepted on the plan's day left off
the list.

==================== SPECIFICATION stage-3.md ====================
# Exposure — Stage 3: dependencies and reading the past

The stage-1 and stage-2 requirements continue to apply, with the changes below. Numbered
section references such as §3 and §10 refer to `stage-1.md`; named sections such as
"Versions" refer to `stage-2.md`.

This stage has three parts. A release says which versions of other packages it works with.
Exposures say which top-level packages bring the vulnerable one in. And the operations team
can read deployments, exposures and the summary as they stood at the end of an earlier day.

## Requirements

A release may carry `"requires"`: a list of up to 10 requirements, each naming another
package of the same ecosystem and a range of its versions:

```json
{"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3,
 "requires": [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]}
```

A release without `requires` requires nothing. Ranges are as in §3, in the ecosystem's order
("Versions"). A requirement names a package other than the release's own, at most once per
release. The package it names need not have a release yet. The release record always shows
`requires`, `[]` when there is none.

A package **requires** another on a deployment when the release of the version the deployment
runs lists it. The requirement **holds** when the deployment runs the required package at a
version inside the requirement's range.

## Top-level packages

A package a deployment runs is **top-level** when no other package the deployment runs
requires it. Every exposure gains `via`: the top-level packages from which the exposure's
package can be reached by following requirements between packages the deployment runs,
including the package itself when it is top-level. Each is named by its package name, in
package order, without repeats; the list is empty when no top-level package reaches it.

```json
{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "wren", "package": "libz",
 "version": "1.4.0", "via": ["api", "worker"], ...}
```

## Plans

Rule 3 of §1 gains a third sentence, and rule 4 is replaced:

3. … After a deployment's upgrades in a plan are carried out together, every requirement of
   an upgraded package holds, and so does every requirement on an upgraded package.
4. A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one
   deployment, which rule 3 allows to be added to the plan together, would close an open
   exposure.

A deployment's upgrades on one day are carried out at the same time.

For example, a deployment runs `libz`, `api` and `worker` at `1.0.0`. Both clients require
`libz` below `1.1.0`, and an advisory covers `libz` below `1.1.0`. The released `api 2.0.0`
requires `libz` at `1.1.0` or newer. The released `worker 2.0.0` requires `libz` from
`1.1.0` up to, but excluding, `2.0.0`. When the deployment has a window and three slots are
available, moving both clients to `2.0.0` and `libz` to `1.1.0` together closes the exposure,
so rule 4 requires a plan that takes fewer than three slots to close it. Moving to the also
released `libz 2.0.0` would break the worker's requirement. With two slots no set fits, and
the exposure may stay open.

## Reading the past

`GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from
0 to the highest accepted `day`. Anything else is `422 validation_failed`, checked after
`limit` and `after`.

With `as_of`, the response shows the fleet as it stood at the end of that day, after every
request whose `day` was at most `as_of`, and nothing later:

- The exposures are those open at the end of that day, with the `version` and `via` they had
  then. `exploited` is whether the advisory's `exploited_day` is at most `as_of`, and
  `overdue` whether `as_of` is greater than `fix_by`.
- The summary's `day` is `as_of`, and its counts and `risk` are worked out from those
  exposures with weights on that day (§11).

Every other query parameter of `GET /exposures` applies as without `as_of`.

`GET /deployments/{deployment_id}` accepts `as_of` too, with the same rule, and shows the
deployment as it stood at the end of that day: the criticality and windows it had then, what
its latest scan up to that day reported, and that scan's `day` as `last_scan_day` (`null`
when there was none).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-2 service. Its releases
require nothing, every package keeps its ecosystem, and the quarter continues from where the
export left it. A response completed before the export is repeated exactly as it was. After
such an import, `as_of` must also be at least the highest `day` the document records;
earlier is `422 validation_failed`.

## A starting policy

The policy of §14 applies, with one change: an upgrade is added only when rule 3 allows it
to be added to the plan; the version it moves to is the oldest that closes the exposure and
that rule 3 allows. An exposure that no such version closes is passed over. When a walk adds an
upgrade, walk the list again. When a walk adds nothing, take the first exposure on the list
that a set of upgrades of its deployment, which rule 3 allows to be added to the plan
together, would close; add such a set with the fewest upgrades and walk again. Stop when
there is none.

==================== SPECIFICATION stage-2.md ====================
# Exposure — Stage 2: ecosystems and the dashboard

The stage-1 requirements continue to apply, with the changes below. Numbered section
references such as §3 and §9 refer to `stage-1.md`.

This stage has six parts. Packages now come from several ecosystems, each with its own way
of writing and ordering versions. Upgrades of one package to one version share a slot. The
feed can yank a release, and a deployment can be frozen. The service can take over the state
of a stage-1 service. And operations gets a dashboard in the browser.

## Ecosystems

Every package belongs to an **ecosystem**: `plain`, `wren`, `heron` or `crane`. A package is
its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages,
each with its own releases and advisories. A deployment may run both.

A release, an advisory and each entry of a scan's `packages` may carry `"ecosystem"`. Without
it, the package is in `plain`. Any other value is `422 validation_failed`. Wherever §1-§14
speak of a package, they mean a package in its ecosystem.

Every record that names a package carries its ecosystem beside it:

```json
{"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}}
{"advisory": {"advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}}
{"deployment": {..., "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.9"}]}}
{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}
{"plan": {..., "upgrades": [{"deployment_id": "d1", "ecosystem": "heron", "package": "libz",
                             "version": "2.0"}]}}
```

A deployment's `packages` are in order of ecosystem name, then package name, each compared
as a string (§3).

`GET /exposures` takes one more optional query parameter, `ecosystem`: only the exposures of
packages in that ecosystem. Any other value is `422 validation_failed`.

## Versions

Each ecosystem has its own version text and its own order, below. Where a version is
expected (a release, a range, a scan), text that is not a version of the package's
ecosystem, or is longer than 64 characters, is `422 validation_failed`. A range's bounds are
in its advisory's ecosystem.

Two versions are **the same version** when neither is older than the other, even when they
are written differently. Every rule that compares versions uses this order, and every rule
about a released version means the same version, not the same text.

Records keep a version as the request that gave it wrote it: a release as released, ranges
as published, a deployment's `packages` and an exposure's `version` as the latest scan wrote
them, and an upgrade as the plan wrote it.

Below, a **number** is a non-negative integer written in decimal with at most 9 digits and no
leading zero (`0` itself is allowed). Strings compare character by character as in §3.

### plain

As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by
component.

### wren

`MAJOR.MINOR.PATCH`, optionally followed by `-` and a pre-release, optionally followed by `+`
and build metadata: `1.4.0`, `1.4.0-rc.2`, `1.4.0+exp.7`, `1.4.0-rc.2+exp.7`.

- `MAJOR`, `MINOR` and `PATCH` are numbers.
- A pre-release and build metadata are each one or more identifiers separated by dots. An
  identifier is one or more of the characters `0-9`, `A-Z`, `a-z` and `-`.
- A pre-release identifier made only of digits is numeric and must be a number. Any other
  identifier is alphanumeric.

Two `wren` versions compare by these rules, in order:

1. `MAJOR.MINOR.PATCH`, as in `plain`.
2. A version without a pre-release is newer than one with a pre-release.
3. Two pre-releases compare identifier by identifier from the left, at the first pair that
   differs: two numeric identifiers as numbers, two alphanumeric identifiers as strings, and
   a numeric identifier is newer than an alphanumeric one. A pre-release whose identifiers
   are all equal to the first identifiers of a longer one is older than it.
4. Build metadata is ignored.

### heron

An optional epoch and `!`, then a release, then at most one suffix: `2.0`, `1.4.2`, `1!0.3`,
`2.0rc1`, `2.0.post3`, `3.1.dev0`.

- The epoch is a number. A version without one has epoch 0.
- The release is one to five numbers separated by dots.
- The suffix is one of `a`, `b` or `rc` followed by a number, or `.post` or `.dev` followed
  by a number. Nothing else may follow the release.

Two `heron` versions compare by these rules, in order:

1. The epoch, as a number.
2. The release, component by component as numbers, the shorter one taken as followed by
   zeros.
3. The suffix: `.dev` is older than `a`, which is older than `b`, then `rc`, then no suffix,
   then `.post`.
4. Two suffixes of the same kind, by their number.

### crane

An optional epoch and `:`, then an upstream part, then optionally `-` and a revision:
`1.2`, `1.2-3`, `2:0.9~rc1-1`, `1.10+dfsg.1`.

- The epoch is a number. A version without one has epoch 0.
- The upstream part starts with a digit. The upstream part and the revision are each one or
  more of the characters `0-9`, `A-Z`, `a-z`, `.`, `+` and `~`. A run of digits in either is
  at most 9 digits long and may have leading zeros.
- A version without a revision has revision `0`.

Two `crane` versions compare by the epoch, as a number, then the upstream parts, then the
revisions. Two parts compare by splitting each, from the left, into alternating runs: a run
of characters that are not digits (perhaps empty), then a run of digits (perhaps empty), and
so on to the end. Runs compare in turn, at the first pair that differs:

- Two digit runs compare as numbers; an empty run is 0.
- Two non-digit runs compare character by character. In this order, `~` is older than the
  end of a run, which is older than any letter; letters are older than `.`, which is older
  than `+`. Letters compare as strings.

## Plans

In a plan, the upgrades of one `wren`, `heron` or `crane` package to the same version take
one slot together, on however many deployments. Each upgrade of a `plain` package takes a
slot of its own. Rules 3 and 4 of §1 count slots, not upgrades:

3. … A plan's upgrades take at most `slots` slots, with at most one upgrade per deployment
   and package.
4. A plan's upgrades take fewer than `slots` slots only when no further upgrade allowed by 3
   would close an open exposure.

Upgrades of `heron libz` to `2.0` on `d1`, `d2` and `d3` take one slot; an upgrade of
`heron libz` to `2.1` on `d4` takes a second, and one of `crane libz` to `2.0` a third.

## Yanked releases

```
POST /yanks      feed
{"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 9}
→ 200 {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}}
```

The feed yanks a release that should no longer be installed. `ecosystem` is optional, as
for a release; `version` names a released version, and the answer names that release as it
was released. A version that has not been released is `409 unknown_release`; a release
already yanked is `409 already_yanked`. A yank takes an `Idempotency-Key` as in §12.

From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released
versions that are not yanked. A scan may still report a yanked release.

## Freezes

```
POST /freezes      team (own deployments), ops
{"deployment_id": "d1", "from": 12, "until": 15, "day": 10}
→ 201 {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}}
```

`from` is a day, at least `day`; `until` is a day, at least `from`. An unknown deployment, or
another team's to a team, is `404 not_found`. A freeze takes an `Idempotency-Key` as in §12.

A deployment is frozen on every day from `from` to `until` of each of its freezes. On a day
it is frozen, a plan has no upgrade of it, whatever its windows (rule 3 of §1).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-1 service. Every package
in it is in `plain`, and the quarter continues from where the export left it. A response
completed before the export is repeated exactly as it was.

## Dashboard

`GET /dashboard` serves a page for the operations team and needs no token. It is served by
the service itself and loads nothing from any other host. Server-side and client-side rendering are both
permitted.

The page must expose the `data-testid` attributes below. Additional elements are permitted
and the visual design is the team's choice.

| `data-testid` | Element |
|---|---|
| `dashboard-token` | Text input for the ops token |
| `dashboard-open` | Button. Reads the fleet with the token in `dashboard-token` and shows it |
| `dashboard-refresh` | Button. Reads the fleet again, keeping the token and the ecosystem filter |
| `dashboard-error` | Visible, with a message, when the token is not the ops token. No part of the fleet is shown with it. Absent or hidden otherwise |
| `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` | The five fields of `GET /summary`, each as a plain decimal integer |
| `exposures-ecosystem` | `select` with five options, whose values are the empty string (every ecosystem) and the four ecosystems. Choosing one shows the matching exposures |
| `exposures` | Container. Its children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order |
| `exposure-{deployment_id}/{advisory_id}` | One exposure's row |
| `exposure-{deployment_id}/{advisory_id}-package` | The ecosystem and the package, as `heron libz` |
| `exposure-{deployment_id}/{advisory_id}-version` | The exposure's `version` |
| `exposure-{deployment_id}/{advisory_id}-due` | The exposure's `fix_by`, as a plain decimal integer |
| `exposure-{deployment_id}/{advisory_id}-state` | `exploited` when the exposure is exploited, else `overdue` when it is overdue, else `open` |

Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible.

## A starting policy

The policy of §14 applies, with every package in its ecosystem, every version compared in
that ecosystem's order, slots counted as in "Plans", no deployment frozen on the plan's day
and no yanked release. The version an upgrade moves to is the oldest that closes the
exposure and leaves the plan's upgrades taking at most `slots` slots; an exposure that no such version closes is passed over, and the walk goes on to the
end of the list. The upgrade it adds names the release as it was released.

==================== SPECIFICATION stage-1.md ====================
# Exposure — Stage 1: what runs, what is exposed, what to patch

This stage defines the initial service and its API.

Work from the requirements in this document. Source code, API documentation and schemas from
existing products in this domain must not be used.

## 1. Scope

Exposure is the backend that tracks which software an organization's deployments run, which
published advisories that software is exposed to, and which upgrades to make each day with
the maintenance time available. Only the HTTP API is required.

The service does not run the fleet. A security feed publishes releases and advisories, a
scanner reports what each deployment runs, and operations asks each day for a patch plan.
Which upgrades go on the plan is the service's decision.

The following apply to all operations, including concurrent requests and retries:

1. What a deployment runs is what its latest scan reported. Nothing else changes it.
2. A deployment is exposed to an advisory exactly while it runs the advisory's package at a
   version inside one of the advisory's ranges.
3. A plan upgrades only deployments whose windows include the plan's day, only packages the
   deployment runs, and only to a released version newer than the one it runs. It makes at
   most `slots` upgrades and at most one per deployment and package.
4. A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would
   close an open exposure.
5. An exposure's fix-by day is set when the exposure opens and never changes.

Days are integers and all arithmetic is exact. Vulnerability scanning, exploit detection,
installing software and notifying people are out of scope. Teams and deployments all exist
before they can be referenced.

## 2. Delivery and deployment

Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and
starts the service without manual setup. Language, framework and storage are unrestricted.

The submitted `Dockerfile` is built, the resulting image is started with `-e PORT=<port>`
and a port mapping, and only its HTTP behaviour is exercised. Runtime networking has no
outbound access.

### Resource limits

| Limit | Value |
|---|---|
| CPU | 2 vCPU |
| Memory | 3 GiB |
| Start to first healthy response | 60 s |
| Concurrent requests | up to 50 in flight |
| Data volume | up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days |
| Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`) |
| Outbound network | available during `docker build`, **none at run time** |
| Disk | kept across a restart of the container |

State survives a restart of the container, including one that gives the process no chance to
shut down: every response the service has sent stays true after it.

## 3. Days and versions

**Days.** Every request that changes state carries `day`, an integer 0 or more. The service
takes the day from the request and never from its own clock. A request whose `day` is lower
than the highest `day` the service has accepted is refused with `409 stale_time`, changing
nothing. The highest accepted `day` rises only with a `200` or `201` response. A day `d` is
in a deployment's windows when `d mod 7` is one of its `windows`.

**Versions.** A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9
digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing
else. Versions compare component by component, as numbers: `1.10.0` is newer than `1.9.0`.
Any other text where a version is expected is `422 validation_failed`.

**Ranges.** A range is `{"introduced": <version or null>, "fixed": <version or null>}`. A
version `v` is inside it when `introduced` is null or `v` is at least `introduced`, and
`fixed` is null or `v` is older than `fixed`. When both are versions, `introduced` is older
than `fixed`.

**Names.** A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`. Ids (`team_id`,
`deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`. Wherever names or ids
give an order, they compare as strings, character by character.

## 4. Runtime contract

- `GET /health` returns `200` once the service is ready.
- Errors are `{"error": {"code": "<code>", "message": "<text>"}}` with the status given in
  this document. A malformed body, a missing field, a wrong type or a value out of range is
  `422 validation_failed`. A request body, or an object inside it, with a field that is not
  named for it is `422 validation_failed`. An unknown id in a path is `404 not_found`.
- A request is checked in this order, and the first failure is the response: the token, what
  the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3),
  then the state the request needs.
- `POST /_test/reset` replaces all state with the body below and returns `204`. An invalid
  body is `422 validation_failed` and changes nothing.

```json
{
  "teams":       [{"team_id": "t1", "token": "..."}],
  "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]}],
  "feed_token": "...", "scanner_token": "...", "ops_token": "..."
}
```

Ids and tokens are unique non-empty strings. `criticality` is an integer from 1 to 5.
`windows` is a non-empty list of distinct integers from 0 to 6. Every deployment's `team_id`
is a listed team. After a reset the highest accepted `day` is 0 and there are no releases,
advisories, scans or plans.

## 5. Callers

Every endpoint except `/health` and the `/_test/` endpoints requires
`Authorization: Bearer <token>`. A missing or unknown token is `401 unauthenticated`. A token
that is known but not allowed to make the call is `403 forbidden`.

| Caller | May |
|---|---|
| feed | publish releases and advisories; flag an advisory exploited |
| scanner | report scans |
| team | read its own deployments and their exposures |
| ops | ask for plans; change deployments; give new tokens; read every deployment, exposure and advisory, and the summary |

Another team's deployment is `404 not_found` to a team, not `403`.

```
POST /tokens      ops
{"team_id": "t1", "token": "...", "day": 12}
→ 200 {"token": {"team_id": "t1", "day": 12}}
```

Ops gives the feed, the scanner or a team a new token. The body names exactly one of `role`,
`feed` or `scanner`, and `team_id`; anything else is `422 validation_failed`. An unknown
team is `404 not_found`. A token that any caller holds or has held is `409 token_taken`.
From then on the caller's old token is unknown and the new one acts as that caller. The
answer does not repeat the token.

## 6. Releases

```
POST /releases        feed
{"package": "libz", "version": "1.2.0", "day": 0}
→ 201 {"release": {"package": "libz", "version": "1.2.0", "day": 0}}
```

A package exists once it has a release. Releasing a package and version that are already
released is `409 already_released`.

## 7. Advisories

```
POST /advisories      feed
{"advisory_id": "A1", "package": "libz",
 "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
 "severity": 75, "likelihood": 120, "day": 3}
```

`ranges` holds 1 to 10 ranges. `severity` is an integer from 0 to 100 and `likelihood` an
integer from 0 to 1,000 (per mille). The package need not have a release yet. A known
`advisory_id` is `409 already_exists`. Accepted: `201` with

```json
{"advisory": {"advisory_id": "A1", "package": "libz",
              "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
              "severity": 75, "likelihood": 120,
              "published_day": 3, "exploited_day": null}}
```

```
POST /advisories/{advisory_id}/exploited      feed
{"day": 9}
→ 200 {"advisory": {..., "exploited_day": 9}}
```

An advisory already flagged is `409 already_exploited`. `GET /advisories/{advisory_id}`
(ops) returns `{"advisory": {...}}`.

## 8. Deployments and scans

```
POST /deployments/{deployment_id}/scans      scanner
{"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]}
→ 200 {"deployment": {...}}
```

The list replaces everything the deployment runs; an empty list means it runs nothing. A
package listed twice is `422 validation_failed`. A package and version that have not been
released is `409 unknown_release`.

```
GET /deployments/{deployment_id}       team (own), ops
{"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                "windows": [0, 3],
                "packages": [{"package": "libz", "version": "1.0.0"}],
                "last_scan_day": 4}}
```

`packages` is in package order. `last_scan_day` is `null` before the first scan.

```
POST /deployments/{deployment_id}/changes      ops
{"day": 20, "criticality": 5, "windows": [1, 4]}
→ 200 {"deployment": {...}}
```

A change carries `day` and at least one of `criticality` and `windows`, each as in §4. From
the change's `day` on, the deployment has the new values: its record, its weights (§11) and
the plans asked for after the change (§10) use them. A change does not move the fix-by day
of an exposure already open.

The scanner reports a deployment on the first day it sees a change in what it runs. What
runs changes when a team carries out an upgrade from a plan, and when a team deploys on its
own.

## 9. Exposures

An exposure is one deployment exposed to one advisory (§1, rule 2). It opens on the day
rule 2 starts to hold, through a scan or through the advisory's publication, and closes on
the day it stops holding. An exposure that closes and later holds again is a new exposure.

```json
{"deployment_id": "d1", "advisory_id": "A1", "package": "libz", "version": "1.0.0",
 "opened_day": 4, "fix_by": 34, "exploited": false, "overdue": false}
```

- `version` is the version the deployment runs.
- `fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to
  69 and `+ 180` below 40.
- `exploited` is true once the advisory has an `exploited_day`.
- `overdue` is true when the highest accepted `day` is greater than `fix_by`.

`GET /exposures` returns `{"exposures": [...], "has_more": bool}`: the open exposures in
`deployment_id` order, then `advisory_id`. A team sees only its own deployments' exposures;
ops sees all. Optional query parameters: `deployment_id` (only that deployment's), `limit`
(1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues
with the exposures that sort after it). A `deployment_id` that is unknown, or is another
team's to a team, is `404 not_found`. A `limit` outside its range or an `after` that is not
two ids joined by `/` is `422 validation_failed`.

## 10. Plans

```
POST /plans           ops
{"day": 7, "slots": 12}
→ 201 {"plan": {"day": 7, "slots": 12,
                "upgrades": [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]}}
```

`slots` is an integer from 0 to 1,000. The plan follows rules 3 and 4 of §1. There is one
plan per day: asking for a plan for a day that already has one is `409 already_planned`.

An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's
version. A plan changes nothing a deployment runs (§1, rule 1). Each deployment's team
carries out the plan's upgrades for it on the plan's day, and the scanner reports the
result (§8).

## 11. Risk and the quarter's loss

An open exposure's **weight** on day `d` is

```
weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1)
                                × (5 if d > fix_by else 1)
```

with the criticality the deployment has on day `d` (§8).

`GET /summary` (ops) returns the fleet as of the highest accepted `day`:

```json
{"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14, "risk": 187400}
```

`exploited_open` counts open exposures whose `exploited` is true. `risk` is the sum of the
weights of the open exposures on that day.

A quarter's **loss** is the sum, over its days, of the weights of the exposures that hold
once that day's plan has been carried out.

## 12. Retries

`POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`,
`POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and
`POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or
invalid one is `422 validation_failed`.

Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new
token. Repeating a request with the same key and the same body returns the first response
again, status and body, and changes nothing: no second release, advisory, scan, change or
plan. That includes a first response that was a refusal. The same key with a different body
or on a different path is `409 idempotency_key_reuse`. A repeat is recognised before the
`stale_time` check, so a retry of an earlier request still returns its response.

A repeat is recognised after a restart of the container (§2).

## 13. State transfer

`GET /_test/export` returns a JSON document from which `POST /_test/import` restores the
service: the teams, deployments and tokens of the reset, every release, advisory, scan,
change, new token, exposure and plan, the highest accepted `day`, and the completed
responses of §12. A successful import returns `204`. After an import, the service behaves as
the exporting one would have. The format of the document is the service's own. An import of
a document the service did not produce is `422 validation_failed` and changes nothing.

## 14. A starting policy

The following policy satisfies this document. It is a starting point, not a requirement.

> For a plan, list each open exposure on a deployment whose windows include the plan's day
> and which some released version newer than the one the deployment runs would close. Rank
> them by weight on that day, highest first; on a tie, the lower `deployment_id`, then the
> lower `advisory_id`. Take them in order: if the plan has no upgrade yet for that
> deployment and package, add one to the oldest released version newer than the one the
> deployment runs that lies outside every range of that advisory. Stop when the plan has
> `slots` upgrades or the list ends.

How well a quarter went is its loss (§11). A service that plans better than this policy ends
the same quarter with a lower one.

==================== RULINGS plan/rulings-1.md ====================
# Stage 1 rulings (lead)

Basis: auditor reading at 0d873ce (audit/stage-1.md, A1–A18). Rules of ruling: one behaviour that satisfies every reading wins; else most literal (specific > general, worked example > both); silence → careful reader, marked ASSUMPTION. No ruling adds a requirement.

**R1 (A1) POST /tokens body.** Relied on: §5 "The body names exactly one of `role`, `feed` or `scanner`, and `team_id`; anything else is `422 validation_failed`" and the example `{"team_id": "t1", "token": "...", "day": 12}` → `{"token": {"team_id": "t1", "day": 12}}`. The sentence is garbled; we take the behaviour that satisfies every reading: besides `token` and `day`, the body carries exactly one target designator, from `team_id` (an id string → that team), `feed` (value `true`), `scanner` (value `true`), `role` (value `"feed"` or `"scanner"`). Zero designators, two or more, any other key, or another value → 422. Answer: `{"token": {<the designator exactly as given>, "day": <day>}}`, e.g. `{"token": {"feed": true, "day": 12}}`; never the token. Unknown `team_id` → 404 not_found (state step, before token_taken). ASSUMPTION for the feed/scanner forms and their answer shape. Tests must only rely on the `team_id` form for pass/fail beyond this; the other forms are checked for being accepted as above.

**R2 (A2) windows** are stored and echoed as given (order preserved). Relied on: §8 "the deployment has the new values". ASSUMPTION; tests must not depend on order of `windows` beyond equality as a set — builder echoes as given.

**R3 (A3) order of `upgrades`** is unspecified: tests compare as a set; builder returns (deployment_id, package) order.

**R4 (A4) which responses a key remembers.** Relied on: §4 check order "the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state". Responses decided before the repeated-key step (401, 403, 404 path, 422 body/key) are not remembered; the key stays free. Responses from `stale_time` and from state checks (409s, 404 unknown team in body) and all successes are remembered and replayed, including after restart and import.

**R5 (A5) "same body"** = equal parsed JSON (key order and whitespace ignored). Same path = same method + exact path.

**R6 (A6) Idempotency-Key** missing or not 1–200 characters → 422 at the body step (after path ids, before repeated key). Any characters a header can carry are valid. ASSUMPTION for position (§12 calls it 422 validation_failed, which §4 places at the body step).

**R7 (A7) integers** are JSON integers only; `true`, `75.0`, `1e2`, strings → 422.

**R8 (A8) day** is any non-negative JSON integer, no upper bound; fix_by and risk are computed exactly (§3 "all arithmetic is exact"). Builder must not overflow on large days. Other integer fields have their stated ranges.

**R9 (A9) reset.** Ids must match §3's id pattern (§3 "Ids ... match"); tokens are non-empty strings, unique across teams and the three roles (§4 "Ids and tokens are unique"); empty `teams`/`deployments` lists allowed; volume limits are not validation; reset clears all releases, advisories, scans, plans, changes, token history and idempotency records.

**R10 (A10) query parameters.** Unknown parameters are ignored (no sentence names them). An empty or repeated known parameter is 422 (a value out of range). ASSUMPTION; tests do not fail on unknown parameters.

**R11 (A11)** a range missing `introduced` or `fixed` → 422 (missing field, §4). Ranges where introduced ≥ fixed → 422 (§3).

**R12 (A12)** confirmed: a scan that changes the version but keeps it inside the advisory's ranges keeps the exposure (same opened_day, fix_by; `version` updated). Stop holding then holding again — even the same day across two scans — is a new exposure with opened_day of that day (§9 "An exposure that closes and later holds again is a new exposure").

**R13 (A13)** confirmed as the auditor reads it. Rule 4 is violated iff the plan has fewer than `slots` upgrades and some (deployment whose windows include the day, package it runs) has no upgrade in the plan and some released version newer than the run version lies outside every range of at least one open exposure of that deployment on that package. Upgrades that close nothing, or close one and open another, are allowed by rule 3 (quality only).

**R14 (A14)** order among failures: body 422s (incl. duplicate package in a scan) → repeated key → stale_time → state errors in the order the sentences are written (unknown team 404 before token_taken; unknown_release after stale_time).

**R15 (A15)** GET /_test/export must answer within 1 s at full volume (§2 table names 10 s only for reset and import).

**R16 (A16)** Authorization: exactly `Bearer ` followed by the token; anything else → 401. ASSUMPTION.

**R17 (A17)** unknown routes/methods: 404 (or 405) with the error shape; never 5xx. Not a failure unless 5xx.

**R18 (A18)** every accepted scan sets `last_scan_day` to its day, even when the list is unchanged.

## Additions after tester's seal (b561617)

**R19** A request whose response never reached the client because the container was killed, retried with the same key and body, must get the response the service produced for it (for a release that was stored: the original 201, not already_released). Relied on: §12 "Repeating a request with the same key and the same body returns the first response again ... and changes nothing" and "A repeat is recognised after a restart of the container (§2)". The effect and its remembered response are stored atomically. Tester's reading confirmed.

**R20** §13 "An import of a document the service did not produce is 422 validation_failed and changes nothing": garbage, `{}`, `[]`, a reset body, a `{teams:[],deployments:[]}` document and a truncated export each → 422 with no state change. Tester's reading confirmed.

==================== RULINGS plan/rulings-2.md ====================
# Stage 2 rulings (lead)

Basis: auditor reading at a44c465 (audit/stage-2.md, B1–B20). Stage-1 rulings R1–R20 continue unless stage 2 changes the sentence they rest on. Same method as stage 1. Numbering continues: Q1…

**Q1 (B3) same version, any spelling.** Relied on: "Two versions are the same version when neither is older than the other ... every rule about a released version means the same version, not the same text." Confirmed for already_released, already_yanked, unknown_release (scan entries, yanks), "newer than", range membership and "introduced older than fixed". So heron `2.0` then `2.0.0` → 409 already_released; wren `1.0.0+a` then `1.0.0+b` → 409; crane `1.2`, `1.2-0`, `0:1.2`, `1.02` are one version; a scan of `2.0.0` when `2.0` is released → 200; a yank of `2.0.0` when `2.0` is released → 200 naming `2.0` (as released). A range with bounds equal by order but different text → 422.

**Q2 (B4/B5) scan text.** Relied on: "a deployment's `packages` and an exposure's `version` as the latest scan wrote them". A scan that changes only the spelling of the same version keeps the same exposure (opened_day, fix_by unchanged); `packages[].version` and the exposure's `version` show the latest scan's text.

**Q3 (B6) grammar edges.** Confirmed as auditor lists, each from the grammar text:
- wren: numeric pre-release identifier must be a number (no leading zero: `-01` invalid); build identifiers may be all digits with leading zeros; `-` allowed inside identifiers; upper case valid; numeric identifier newer than alphanumeric (literal rule 3); a prefix pre-release is older (`rc` < `rc.1`).
- heron: release of 1–5 numbers (`1` valid); `a`/`b`/`rc` glued (`2.0rc1`), `.post`/`.dev` dotted (`2.0.post3`); `2.0.rc1`, `2.0post3`, upper case → 422; numbers have no leading zero; `2.0` same as `2.0.0`.
- crane: at most one `-` (upstream characters exclude `-`); epoch is a number (no leading zero); revision may start with a letter or `~`; digit runs ≤ 9 digits, leading zeros allowed inside runs (`1.02` = `1.2`).
- All ecosystems: longer than 64 characters → 422.

**Q4 (B10/B11) rule 4 with slots.** Confirmed: slots used = distinct (ecosystem, package, same-version class) among non-plain upgrades + number of plain upgrades. A plan using fewer than `slots` slots must leave no (deployment in window and not frozen on the day, package it runs) without an upgrade for which a released, unyanked, strictly newer version lies outside every range of at least one open exposure there. A candidate that can join a version already chosen in the plan (zero extra slots) counts — if the plan uses fewer than `slots` slots, it must not be left. A plan using exactly `slots` slots may leave closable pairs, including zero-cost joins (quality only).

**Q5 (B12) check order of the new endpoints.** Confirmed. Yank: token, caller (feed), body 422, key 422, repeated key, stale_time, then unknown_release before already_yanked. Freeze: token, caller (team/ops), body 422 (incl. `from` < `day`, `until` < `from`), key, repeated key, stale_time, then unknown or other team's deployment → 404 not_found as a state refusal (remembered under R4, as R1's unknown team).

**Q6 (B1/B2) ecosystem.** Every response record that names a package carries `ecosystem`, including `plain`. In bodies, `null`, `""`, a non-string, wrong case, padding → 422 (any other value). Query `ecosystem` empty, repeated or unknown → 422 (R10 continues).

**Q7 (B15) stage-1 import.** "stage-1 service" = the accepted stage-1 folder (c7e3534) and its export format. A repeat of a key completed before the export returns the old response exactly (equal parsed JSON — no `ecosystem` keys in those old bodies); "A response completed before the export is repeated exactly as it was" is the specific sentence and wins. Everything read or created after the import shows `ecosystem: "plain"`. Foreign or altered documents → 422, nothing changes (R20 continues).

**Q8 (B14) dashboard.**
- (a) Only the ops token opens it; any other token (incl. a valid team/feed/scanner token, or unknown) shows `dashboard-error` with a message and no `summary-*` / `exposure-*` content; after a failed open no earlier fleet stays visible.
- (b) `exposures` has only row children; empty/loading text lives outside it.
- (c) the five summary numbers and `-due` are plain decimal integers, exact for any size (no float parsing).
- (d) the ecosystem select reloads the rows; the summary is not filtered. `dashboard-refresh` keeps token and filter.
- (e) RUN.md contains the way a first visitor gets a filled realistic example within minutes (a seed command using the public API, or an in-page load); auditor reads RUN.md alone. (Dispatch requirement.)
- (f) Putting the token in a URL is a NOTE, not a finding (no sentence requires otherwise); builder should still send it only in the Authorization header.

**Q9 small ones.** Confirmed: (B8) advisory_id unique across ecosystems; (B9) `ecosystem` filters before `after`/`limit`, `has_more` over the filtered list; (B16) plan upgrade order unspecified, compare as a set keyed (deployment_id, ecosystem, package); (B17) no volume limit on yanks/freezes is validated; (B18) yank of a never-released package or ecosystem → 409 unknown_release; (B19) freeze `from` is compared only with the request's `day`; (B13) freezes are never withdrawn, any number, identical ones allowed (201 each with new keys); a freeze does not change plans already stored.

## Additions after tester's seal (777b68f)

**Q10** `dashboard-refresh` "Reads the fleet again, keeping the token and the ecosystem filter": refresh reads with the token that last opened the fleet successfully, and the current filter; it does not clear the token field. If the field was edited after opening, the field's new value is used only by `dashboard-open`. ASSUMPTION; not a rejection ground either way.

**Q11** Dispatch "clear in every state, at phone and desktop width": no horizontal scrolling of the page at 375 px, all controls inside the viewport and usable; the rest judged by hand from screenshots (desktop 1280 px). Tester's reading confirmed.

==================== RULINGS plan/rulings-3.md ====================
# Stage 3 rulings (lead)

Basis: auditor reading at 8d7cdd3 (audit/stage-3.md, C1–C15). Stage-1 rulings R1–R20 and stage-2 rulings Q1–Q11 continue unless stage 3 changes the sentence they rest on. Numbering: P1…

**P1 (C1) edges.** Relied on: "A package **requires** another on a deployment when the release of the version the deployment runs lists it." "Requires" is defined by listing; "holds" is a separate word used only in rule 3. So for top-level and `via`, every listed requirement between packages the deployment runs is an edge, whether it holds or not (reading a).

**P2 (C2) rule 3, third sentence.** Relied on: "The requirement **holds** when the deployment runs the required package at a version inside the requirement's range" and "every requirement of an upgraded package holds, and so does every requirement on an upgraded package."
- A requirement of an upgraded package's new release that names a package the deployment does not run cannot hold, so that upgrade (set) is not allowed.
- "Requirement on an upgraded package U": every package X the deployment runs after the plan (at its new version if X is upgraded, else its current one) whose release lists U; U's new version must be in that range (reading a).
- Requirements that neither belong to nor name an upgraded package are not checked; one already broken before the plan blocks nothing unless it is of or on an upgraded package, and then the set must make it hold.

**P3 (C3) rule 4.** Confirmed as auditor reads it: a set S of upgrades of ONE deployment, of packages the plan does not already upgrade there; plan ∪ S satisfies rule 3 (requirements, ≤ `slots` slots counted with shared non-plain slots and already chosen versions at zero extra cost, released and unyanked, window/freeze); S closes an open exposure that the plan leaves open (closing one while opening another still closes, R13). |S| is not limited. A plan using exactly `slots` slots owes nothing. Deployments out of window or frozen on the plan day contribute no set.

**P4 (C4) as_of text and order.** Relied on: "a day, an integer from 0 to the highest accepted `day`. Anything else is `422 validation_failed`, checked after `limit` and `after`." Text rules as for `limit` (canonical decimal; R10 for repeats/empty). Order: token, caller, path id (404 for unknown/foreign deployment), then `limit`, `after`, `as_of`.

**P5 (C5)** Confirmed: every caller allowed on those endpoints may use `as_of`; refusals that come first (e.g. 403 for a team on /summary) stay first.

**P6 (C6) floor.**
- After an import of a stage-2 export: `as_of` < the highest `day` the document records → 422 (the floor stays while later requests raise the highest day).
- After a reset: no floor. After an import of a stage-3 export: no floor beyond what that document itself carries (its history comes with it; a stage-3 export of a service that had a floor carries the floor).
- After an import of a stage-1 export: the text is silent. ASSUMPTION: the same floor (highest day the document records) — the document has no history either, and a careful reader expects the same treatment. Judges do not reject either answer for days below that floor after a stage-1 import.

**P7 (C7)** Confirmed, as Q7: "A response completed before the export is repeated exactly as it was" is the specific sentence; replayed old release bodies keep their old shape (no `requires`). Everything created after shows `requires`.

**P8 (C8) requirement records.** Relied on: "a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its versions" and "A requirement names a package other than the release's own, at most once per release." So: more than 10, a self-requirement, a duplicate package in one release, a non-list or null `requires`, an entry without a valid `package`/`range`, bounds not in the ecosystem's grammar, bounds not strictly increasing in that order → 422 validation_failed. The record echoes entries in request order with bounds as written. Unknown keys inside an entry (incl. `ecosystem`): handled as this service already handles unknown keys in other body objects — no new rule; not a rejection ground either way. The required package need not have a release.

**P9 (C9)** Confirmed: cycles allowed; packages on a cycle are required by another, so not top-level; `via` is [] when no top-level package reaches the package.

**P10 (C10) starting policy ties.** The text orders sets only by "fewest upgrades". Any such set is valid. For measuring start_loss, tester fixes one documented tie-break (ASSUMPTION, measurement only): fewest extra slots, then the set whose upgrades sort first by (package, version order). Not a rejection ground.

**P11 (C11–C15)** Confirmed: `via` is a list of bare package names in package order (no ecosystem); "the release of the version the deployment runs" is matched by version order (Q1); a read with `as_of` shows every accepted request with `day` ≤ `as_of` at the time of the read (later same-day requests included); the highest accepted day rises only with 200/201, is 0 after reset and the document's after an import; a scan that changes only `via` keeps the exposure (opened_day, fix_by unchanged).

## Additions after tester's seal (d2bbe16)

**P8 corrected (unknown keys in a requirement).** Relied on §4 (stage-1): "A request body, or an object inside it, with a field that is not named for it is `422 validation_failed`." A requirement entry is an object inside the body; its named fields are `package` and `range`. So an entry with any other key (incl. `ecosystem`) → 422. This replaces P8's "not a rejection ground either way". Tester may add these cases by a seal amendment (new digest, saying whether code had been seen).

**P12 (tester's note to auditor) as_of and releases.** Relied on "shows the fleet as it stood at the end of that day, after every request whose day was at most as_of, and nothing later": as of a past day, requirements (hence top-level and `via`) come only from releases accepted with day ≤ as_of; requirements and history survive a kill (§ durability continues).

==================== RULINGS plan/rulings-4.md ====================
# Stage 4 rulings (lead)

Basis: auditor reading at 9e19312 (audit/stage-4.md, D1–D20). R1–R20, Q1–Q11, P1–P12 continue unless stage 4 changes the sentence they rest on. Numbering: S1…

**S1 (D1) "only until the later scan".** Relied on: "Requests are ordered by `day`, and requests with the same `day` by the order the service accepted them." Later = later moment: higher `day`, same day by acceptance order. Confirmed.

**S2 (D2) severity on the day read.** Relied on Rule 5: "the days §9 gives for the advisory's `severity` on the day read: the highest accepted `day`, or `as_of`" and "An advisory has, at a moment, the ranges and severity of its last amendment up to that moment". The severity after every amendment with day ≤ the day read (within the requests `known` admits). An amendment moves fix_by of open exposures; an `as_of` before it shows the old fix_by. Confirmed.

**S3 (D3) exposure identity.** Relied on: "An exposure ... runs from the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of its first moment." One exposure = one continuous run in moment order; same-day intermediate moments count (safe then vulnerable on one day = a new exposure opened that day). A late scan can split a run or move its start earlier; nothing is covered before the advisory's publication moment, so an earlier late scan gives opened_day = published_day. Confirmed.

**S4 (D4) known cutoff.** Relied on: "as if the only requests made were those it accepted before it first accepted a request with a `day` greater than `known`." Only requests that changed state (200/201) count; refusals, repeats and /_test are not "requests made" that change anything. The first request with day > known and everything accepted after it are out — including a late scan with day ≤ known accepted after it (it is in for every known ≥ that later request's day). After an import, all document requests are "before". Confirmed.

**S5 (D5/D10) floors after import.** Stage-3 export: scan below H → 409 stale_time, `known` below H → 422 (spec). Stage-1/2 exports: the text is silent; ASSUMPTION the same H for scans and `known` (as P6 for as_of); not a rejection ground either way.

**S6 (D6) several state errors on one request.** The text orders none among state refusals. ASSUMPTION: `withdrawn` first; judges test single conditions only; a combined case is not a rejection ground.

**S7 (D7) acceptance on a withdrawn advisory.** Relied on: "Amending, withdrawing or flagging (§7) a withdrawn advisory is 409 withdrawn" (names three requests, not acceptances) and "From then on, the advisory exposes nothing" + "An advisory to which the deployment has no open exposure ... is 409 not_exposed". → 409 not_exposed.

**S8 (D8)** Confirmed: "open" is now; with day ≥ the highest accepted day for an acceptance (stale_time) it is the same.

**S9 (D9) acceptance scope.** Relied on: "An exposure is accepted on a day when an acceptance of its deployment and advisory has from at most that day and until at least that day." The acceptance attaches to the (deployment, advisory) pair; a later exposure of the pair inside [from, until] is accepted too. `from` = request day. Accepted exposures stay open (they hold now): counted in open counts; only `overdue` and weight/risk exclude them. Confirmed.

**S10 (D11) late scan naming a release dated after the scan's day.** The text does not forbid it; the release exists when the scan is accepted. ASSUMPTION: accepted (reading A). `as_of` reads between the scan day and the release day show that version; P12 still applies to requirements (only releases with day ≤ as_of). Not a rejection ground either way (neither 409 unknown_release nor acceptance).

**S11 (D14)** `known` on GET /deployments/{id}: not named; ignored as an unknown parameter (R10). Confirmed.

**S12 (D15) dashboard.** Nothing new required; an accepted exposure is never `overdue` (spec). "accepted until n" and leaving accepted ones out of Act first are improvements (notes, not findings).

**S13 check orders.** POST /acceptances: token, caller, body 422 (incl. until < day), key 422, repeated key, stale_time, 404 deployment (unknown or other team's), 409 not_exposed. Amendment/withdrawal/flag: token, caller (feed), path, body 422 (incl. `since` out of 0..day, amendment with neither ranges nor severity), key, repeat, stale_time, 404 unknown advisory, then state refusals (S6). Late scans: up to 14 lower accepted, 15 lower → 409 stale_time; all other kinds keep §3. Confirmed.

## Additions

**S13 corrected (auditor, 03:2x).** Relied on §4: "A request is checked in this order…: the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state the request needs" and "An unknown id in a path is `404 not_found`". The advisory id in POST /advisories/{id}/amendments, /withdrawal and /exploited is a path id. Order: 401, 403, 404 unknown advisory, 422 body, key, repeat, stale_time, then state refusals (S6). So unknown advisory + invalid body → 404; unknown advisory + stale day → 404. POST /acceptances unchanged (its deployment is in the body: 404 after stale_time).

**S14 (tester, auditor obligation 26) late flag read in the past.** Case: flag {"day":30,"since":24}, then as_of in 24..29 without `known` → exploited true, weight ×10 (reading A). Relied on stage 4: "The advisory's `exploited_day` becomes `since`", stage 3: "`exploited` is whether the advisory's `exploited_day` is at most `as_of`", and the specific stage-4 sentence "'Reading the past' shows each day as it is known now, including what a late scan received afterwards says about it", which replaces stage-3's general "and nothing later" for what is known now. Stage-3's view without the late knowledge is what `known` < 30 gives (not exploited). Amendments and withdrawals are different: their text says "From then on", so they never reach back before their own day.

==================== LEAD PLAN plan/stage-4.md ====================
# Stage 4 plan — amendments, withdrawals, late exploits, late scans, known-at reads, acceptances, failed upgrades

Start: copy stage-3/ at c609a23 to stage-4/ (no symlinks), then change. Opened 03:09, ends 07:09 (last stage: repair until accepted or five rejections). Aim: correct revision by ~05:00; up to 4 improvement attempts after.

## Work items, in order
0. Carry-over: KL1 rule-4 completion on planted constraint instances (offer states what changed, with csp4 numbers); plan + scan behind it well under 1 s (lock held by a plan); export R15 margin; import speed; dashboard (rows beyond 50, phone Act-first 3, age ticks / greyed old figures, stray "·").
1. Copy stage-3 → stage-4; Dockerfile/RUN.md paths; tests from stage-4.
2. Amendments and withdrawals (feed, idempotent): ranges/severity changes from a day on; 409 withdrawn; record fields amended_day/withdrawn_day; fix_by uses severity on the day read.
3. Late exploits: `since` (0..day, 422; < published_day → 409 before_publication); exploited_day = since.
4. Exposures over time (RISKY: the core model changes): exposures become intervals over moments (day, accept order); a late scan inserts a run-state change that lasts until the next later scan; amendments/withdrawals change coverage from their day. opened_day = first moment of the interval; reopen after close is a new exposure. Recompute affected deployments' exposure intervals on late scans (≤ 14 days back).
5. Late scans: day ≥ highest − 14 else 409 stale_time (scans only); last_scan_day = max scan day; after stage-3 import, scans before document's highest day → 409.
6. `known` with `as_of` (RISKY: bitemporal reads): state of day as_of as known at end of day `known` = the prefix of accepted requests before the first with day > known. Needs a bitemporal history (accept order index), not just a valid-time one. 422 order after as_of; floor after stage-3 import.
7. Acceptances (team own / ops): 404/409 not_exposed (open exposure now); idempotent; accepted_until on records for the day read; accepted → not overdue, weight 0; rule 4 ignores exposures accepted on the plan's day.
8. Upgrades that fail: nothing new to store; planner must cope (quality).
9. Import of stage-3 export documents: exact replay; floors.
10. Starting policy: stage-3 policy minus accepted exposures (tester's stand-in).
11. Speed/memory: 1 s at full volume with history of moments and known-reads; durability across kill -9; export/import.
12. Dashboard: show accepted/withdrawn state sensibly; keep data-testids.
13. Decision quality (≤4 attempts): slot ranking under shortage (stage-3 loss split: 75–78% slot shortage), failed upgrades (retry), late exploits, acceptances.

## Risky
- Exposure intervals with late scans and amendments (identity, opened_day, fix_by).
- Bitemporal `known` reads and their cost.
- Keeping all stage-1..3 behaviour (replays, imports of stage-1/2/3 documents).
