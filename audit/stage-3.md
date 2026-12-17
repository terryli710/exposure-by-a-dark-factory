# Audit — stage 3 (read from the specification only; no tests, no code looked at)

Format: `- [ ] <n>. <obligation> | <how someone outside could see that it holds>`.
A line is marked `- [x] ... | <short hash>: <evidence>` only by the verdict.
`(C#)` points to an ambiguity below. Stage-1 (audit/stage-1.md) and stage-2 (audit/stage-2.md) obligations and rulings R1-R20, Q1-Q11 continue; they are re-checked with `requires`, `via` and `as_of` present. This file adds the new ones.
Order: requirements, top-level and `via`, plans (rule 3 sentence, rule 4), `as_of` on exposures, summary and deployments, import of a stage-2 export, starting policy, carried-over notes, dashboard.

## Requirements (releases)
- [ ] 1. A release may carry `requires`, a list of requirements; absent means `[]` | release with and without; both 201 | one reading
- [ ] 2. At most 10 requirements: 10 → 201, 11 → 422 validation_failed | releases with 10 and 11 entries
- [ ] 3. `requires` that is not a list (`null`, object, string, number) → 422 (C8) | each body
- [ ] 4. A requirement has exactly `package` and `range`; a missing one, or any other key (also `ecosystem`, `version`) → 422 (C8) | bodies with each variant
- [ ] 5. A requirement's `package` is a package name as in §3 (pattern); anything else → 422 | `"Libz"`, `""`, 65 characters, a number
- [ ] 6. A requirement names a package of the release's own ecosystem; the ecosystem is not written in the requirement | a heron release requiring `libz` is a requirement on `heron libz`; a `crane libz` release does not satisfy it
- [ ] 7. A requirement naming the release's own package → 422 | `app` requiring `app`
- [ ] 8. A package named at most once in a release's `requires`: twice (even with different ranges) → 422 | two entries for `libz`
- [ ] 9. The requirement's `range` is `{"introduced": <version or null>, "fixed": <version or null>}` as in §3 and R11: both keys required, extra key → 422, both null is valid | bodies with a missing key, an extra key, both null
- [ ] 10. The range bounds are versions of the release's ecosystem, in that ecosystem's grammar (64-character limit included); other text → 422 | wren `1.0` as bound → 422, heron `1.0` → 201, crane `1:2-3` → 201 only in crane
- [ ] 11. A range whose bounds are not strictly increasing (introduced not older than fixed, same version in another spelling) → 422 | heron introduced `1.0`, fixed `1.0.0` → 422
- [ ] 12. The package a requirement names need not have a release | requirement on a never released package → 201
- [ ] 13. The release record always shows `requires`, `[]` when none; each requirement and its bounds are shown as written (C8) | read the 201 body; bounds `1.0.0+a` shown as `1.0.0+a`
- [ ] 14. The order of `requires` in the answer is the order of the request (C8) | request `[b, a]` → answer `[b, a]`
- [ ] 15. Releasing the same version again (same version, any spelling) is `409 already_released` whatever its `requires` | second release with other requires → 409; original unchanged
- [ ] 16. A repeat with the same key and body returns the first answer with `requires`, also after a restart; the same key with `requires` changed is `409 idempotency_key_reuse` | repeat, restart, repeat
- [ ] 17. Checks of `requires` are body checks (422 before repeated key, stale_time and state) and a 422 is not remembered under the key (R4) | invalid requires, then valid with the same key → 201
- [ ] 18. A scan is accepted whatever the requirements say: a deployment may run versions whose requirements do not hold, or whose required package it does not run | scan app 2.0.0 requiring libz ≥ 1.1.0 while libz 1.0.0 is scanned → 200
- [ ] 19. `requires` on `plain` releases works like the other ecosystems (plain range bounds) | plain release with requires
- [ ] 20. A yank does not change a release's requirements for the deployments that run it | yank `app 2.0.0` after a scan; `via` of its exposures unchanged

## Requires, holds, top-level, `via`
- [ ] 21. A package a deployment runs requires another on that deployment when the release of the version the deployment runs (the same version in any spelling, Q1) lists it | scan `app 2.0.0`, release stored as `2.0`
- [ ] 22. A requirement holds when the deployment runs the required package at a version inside the range | observable only through plans (obligation 33) and `via` (C1)
- [ ] 23. A package is top-level when no other package the deployment runs requires it; a package nobody requires is top-level even if it requires something | via of exposures of an app
- [ ] 24. Every exposure carries `via`: the package names of the top-level packages from which the exposure's package can be reached by following requirements between packages the deployment runs | read `GET /exposures` in each stage of the examples below
- [ ] 25. A top-level package reaches itself: its own exposures have `via` = its own name | single package, no requirements
- [ ] 26. `via` follows requirements over several steps | a requires b requires c; exposure on c → `["a"]`
- [ ] 27. Several top-level packages reach one: all listed, in package order (string order), without repeats (also when reached by two paths) | diamond a→b, a→c, b→d, c→d, plus e→d: via of d `["a","e"]`
- [ ] 28. `via` names only top-level packages; a middle package is not listed | exposure on c with a→b→c → `["a"]`
- [ ] 29. Requirements naming a package the deployment does not run create no edge | a requires libz, libz not scanned; a is top-level, no change to via of others
- [ ] 30. A cycle: packages that require each other (a→b→a) are not top-level; if no top-level package reaches the exposure's package, `via` is `[]` (C1, C9) | scan a, b in a cycle only; both exposures show `[]`; add a top-level c requiring a: both show `["c"]`
- [ ] 31. A deployment where every package is required by another (no top-level package at all) is valid; every exposure has `via: []` | cycle only
- [ ] 32. `via` uses the requirement lists of the versions the deployment runs now: after a scan that moves `app` to a version that no longer lists `libz`, `libz` becomes top-level, and its exposures' `via` changes to `["libz"]`, the exposure itself (opened_day, fix_by) unchanged | scan, read; scan again, read
- [ ] 33. `via` does not mix ecosystems: requirements are within one ecosystem, so a wren `libz` and a crane `libz` on one deployment have independent `via` | deployment runs both; each exposure lists only names reachable inside its ecosystem
- [ ] 34. A deployment's exposures of the same package from several advisories all carry the same `via` | two advisories on one package
- [ ] 35. `via` is present in every exposure for ops and for teams, and with every filter (`deployment_id`, `ecosystem`, `limit`, `after`) | read as team and ops
- [ ] 36. An exposure opened by an advisory's publication shows `via` as computed at that time and keeps showing the current via after later scans (see 32) | publish after the scan

## Plans: rule 3, third sentence
- [ ] 37. After a deployment's upgrades in a plan are carried out together, every requirement listed by the new release of every upgraded package holds | plan result: for each upgrade, the new version's `requires` are all satisfied by the other packages as they will run (unupgraded: scanned version; upgraded: plan version)
- [ ] 38. A requirement of an upgraded package that names a package the deployment does not run cannot hold, so the upgrade is not allowed (C2) | upgrade offered only to a release whose requirement names an unscanned package → never in a plan
- [ ] 39. Every requirement on an upgraded package holds after the upgrades: each package the deployment runs after the plan whose release lists the upgraded package has its range containing the upgraded package's new version (C2) | `libz` never moved beyond an unupgraded `worker`'s range
- [ ] 40. A requirement on an upgraded package by a package that is itself upgraded is checked against the requirer's new release | example of the spec: api 2.0.0 and libz 1.1.0 together
- [ ] 41. Upgrades are carried out at the same time: no intermediate state matters, so an upgrade set that is valid only together (api and libz) is allowed | plan contains both
- [ ] 42. The sentence adds to rule 3 (windows, frozen days, released, not yanked, strictly newer, one per deployment and package, at most `slots` slots); every plan satisfies all | check each plan against all conditions
- [ ] 43. The sentence applies to every upgrade in a plan, also upgrades that close no exposure | plan never holds an upgrade that breaks a requirement even if it closes something
- [ ] 44. Requirements already violated before the plan do not stop upgrades of packages unrelated to them; they stop an upgrade of an upgraded package's own requirements or requirements on it unless fixed by the set (C2) | deployment with a violated requirement between x and y; an upgrade of z unaffected
- [ ] 45. A requirement of a package that is not upgraded and names a package that is not upgraded is not checked | unrelated violation does not block
- [ ] 46. The example of the specification: deployment runs libz, api, worker at 1.0.0 (plain, three slots, in window); `api 2.0.0` requires libz ≥ 1.1.0; `worker 2.0.0` requires libz ≥ 1.1.0, < 2.0.0; `libz 1.1.0`, `libz 2.0.0` released | with 3 slots (or more), the plan takes all three upgrades (api 2.0.0, worker 2.0.0, libz 1.1.0) or another valid set that closes the exposure; never `libz 2.0.0`; never `libz` alone
- [ ] 47. Same example with 2 slots (and 1, 0): the exposure may stay open (any valid plan; no violation of rule 3) | plans with 2 slots hold no breaking upgrade
- [ ] 48. Same example in wren/heron/crane: `api`, `worker` and `libz` each take their own slot (different packages), so the count is the same; two deployments upgrading `libz` to the same version share a slot (Q4 stage 2) | counts

## Plans: rule 4
- [ ] 49. A plan takes fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure (C3) | plan with slots left, then for every deployment in window and not frozen, search (small cases: all subsets of candidate upgrades) for a set that is allowed with the plan and closes a further open exposure; none may exist
- [ ] 50. The set is of one deployment; its size is not limited to one upgrade; it may consist of several packages whose upgrades are allowed only together | example 46 with exactly 3 free slots
- [ ] 51. A set counts only when the plan with it still takes at most `slots` slots (shared slots count once, plain upgrades one each) | with 2 free slots, the set of three is not required; with 3 it is
- [ ] 52. A set may join slots the plan already uses at no extra cost (same ecosystem, package and same version) | a set whose upgrades all go to versions the plan already chose elsewhere is counted for free
- [ ] 53. The set is added to the plan together with the upgrades already on that deployment: rule 3 is checked for the union (requirements of the union hold after all are carried out) | a plan already moving `api` on d1 and a candidate set containing `libz` on d1
- [ ] 54. A plan that uses exactly `slots` slots may leave closable sets (quality only) | no rejection
- [ ] 55. Deployments whose windows do not include the plan's day, or that are frozen on that day, contribute no set | frozen/no-window deployment with a closable exposure may stay open at any slot count
- [ ] 56. Only sets that close an open exposure matter (a set that opens another exposure as it closes one still counts as closing, R13) | rule 4 ok
- [ ] 57. An exposure that the plan already closes is not "open" for rule 4; a set must close another one (C3) | plan closes E1 on d1; a set that would only add nothing new is not required
- [ ] 58. Rule 4 and yanked releases: a yanked version is never a candidate | yank, then plan with spare slots; exposure may stay open if only the yanked version closes it
- [ ] 59. Rule 4 holds with zero slots (plan empty), with `slots` of 1000, and across `plain` and the other ecosystems mixed | random cases
- [ ] 60. Plans stay within 1 s at full volume with requirements on every release (up to 10 each), 30 packages per deployment, 300 deployments, 600 advisories, 3000 releases, with the set search of rule 4 (performance, only against the specified volume) | plan at day 150 of a full run; timing in the verdict
- [ ] 61. A plan's upgrades name the release as it was released, with ecosystem, as in stage 2 | plan record
- [ ] 62. `POST /plans` stays idempotent and `409 already_planned` applies as before | repeat

## Reading the past: `as_of` (exposures, summary)
- [ ] 63. `GET /exposures` and `GET /summary` accept `as_of`: an integer from 0 up to the highest accepted day, inclusive | `as_of=0`, `as_of=highest` → 200
- [ ] 64. `as_of` that is not an integer text (`abc`, `1.5`, `-1`, `+1`, ` 1`, `1e2`, empty, `null`), above the highest accepted day, or given twice → 422 validation_failed (C4) | requests
- [ ] 65. The highest accepted day is the highest day of a 200 or 201 so far; a refused request (409 stale_time, 422) does not raise it; after a reset it is 0 | refused scan on day 50; `as_of=50` → 422
- [ ] 66. `as_of` is checked after `limit` and `after` (a bad `limit` and a bad `as_of` → one 422 either way; a 404 from `deployment_id` or other earlier checks comes first, C4) | combos
- [ ] 67. `as_of` on `GET /summary`: other callers: ops only as before (team 403, no token 401), checked before `as_of` | team token with bad as_of → 403
- [ ] 68. Without `as_of` nothing changes: `as_of` equal to the highest accepted day gives the same exposures, `exploited`, `overdue` and summary as no `as_of` except that `summary.day` is that day (equal) | compare for several days
- [ ] 69. With `as_of`, the exposures are those open at the end of that day, after every request whose day was at most `as_of` and nothing later | model replay of accepted requests with day ≤ as_of
- [ ] 70. An exposure opened by a scan or advisory on day D is shown for `as_of ≥ D`, not before; one closed on day E is shown for `as_of < E`, not from E on; one opened and closed within the same day D is never shown | sequences T4, T5
- [ ] 71. An exposure that closed and held again is a new exposure: `as_of` in between shows nothing; after the new opening shows the new `opened_day` and `fix_by` | T5
- [ ] 72. `version` and `via` are those of the exposure at the end of `as_of`: `version` as the latest scan up to that day wrote it (text), `via` as then computed | scan respells, then moves; read at each day
- [ ] 73. `opened_day` and `fix_by` are as they were (unchanged by criticality changes) | change then read
- [ ] 74. `exploited` is whether the advisory's `exploited_day` is at most `as_of`; the later flag is not shown | flag day 9; `as_of=8` false, `as_of=9` true
- [ ] 75. `overdue` is whether `as_of` is greater than `fix_by` (not the highest accepted day) | exposure with fix_by 9: `as_of=9` false, 10 true
- [ ] 76. Every other query parameter applies as without `as_of`: `deployment_id`, `ecosystem`, `limit`, `after`, `has_more`, team visibility, order by deployment_id then advisory_id | read pages with and without
- [ ] 77. `after` is a cursor over the as_of list; an `after` that is not present in that list still works as in stage 1 | page through as_of lists
- [ ] 78. Exposures of advisories published after `as_of` or of packages scanned after `as_of` do not appear; the advisory itself keeps no history requirement | read
- [ ] 79. Summary with `as_of`: `day` is `as_of`; `open_exposures`, `overdue`, `exploited_open` counts and `risk` are computed from the as_of exposures with weights on that day: criticality × severity × (10 if exploited_day ≤ as_of) × (5 if as_of > fix_by) | model
- [ ] 80. The criticality in the as_of weights is the deployment's criticality at the end of `as_of` (a change of day ≤ as_of applies, a later one does not) | change day 20; summary as_of 19 and 20
- [ ] 81. Reads with `as_of` change no state, raise no day, and are not affected by later requests except more requests with day ≤ `as_of` (a request with the same day as the highest still counts) | T10
- [ ] 82. History is exact for every day of a quarter of 180 days at full volume (300 deployments, 600 advisories, 3000 releases), for any `as_of` from 0 up (including 0 and the middle) | full-size comparison with my own replay
- [ ] 83. A read with `as_of` answers within 1 s at full volume, with 500 rows, with a day far in the past | timing
- [ ] 84. History survives a restart (also a kill) and an export/import round trip: after either, every `as_of` read equals what it was | restart, compare many as_of reads
- [ ] 85. Export stays within 1 s (R15) and import within 10 s with history and requirements at full volume | timing

## Reading the past: deployments
- [ ] 86. `GET /deployments/{id}` accepts `as_of` with the same rule (0 to highest accepted day; else 422) for team (own) and ops (C5) | requests
- [ ] 87. Check order for it: token, caller, unknown or foreign deployment 404, then `as_of` 422 (C4) | `as_of=abc` on unknown id → 404
- [ ] 88. With `as_of`, the deployment shows criticality and windows as they stood at the end of that day (reset values if no change by then; changes with day ≤ as_of applied) | change on day 20
- [ ] 89. `packages` are what the latest scan up to that day reported (as written, ecosystem included, in the stage-2 order); `last_scan_day` is that scan's day, `null` and `packages: []` when there was no scan by then | read before first scan
- [ ] 90. A scan repeated with the same list on a later day moves `last_scan_day` (R18) in the as_of view from its day on | scans on day 3, 9
- [ ] 91. `team_id`, `deployment_id` unchanged; windows as given, order preserved (R2) | read
- [ ] 92. Without `as_of` the deployment answer is unchanged from stage 2 | read

## Import of a stage-2 export
- [ ] 93. `POST /_test/import` accepts a document exported by the stage-2 service (accepted folder at the end of stage 2: 05f0c74) → 204 | import a stage-2 export taken from that revision
- [ ] 94. Its releases require nothing; exposures read after the import have `via` computed with no requirements (every package top-level, `via` = its own name) | read
- [ ] 95. Every package keeps its ecosystem; exposures, deployments, plans after import read as in stage 2 plus `via` | read
- [ ] 96. The quarter continues from where the export left it (highest day, tokens, yanks, freezes, plans, scans) | requests after
- [ ] 97. A response completed before the export is repeated exactly as it was: same status and parsed JSON; old release bodies have no `requires` key (C7) | replay keys
- [ ] 98. After such an import `as_of` below the highest day the document records → 422; at or above it, up to the highest accepted day, → 200 and shows the state at that day (C6) | floor `H`: `as_of=H-1` 422, `as_of=H` 200
- [ ] 99. The floor holds for exposures, summary and deployments alike | three endpoints
- [ ] 100. Requests after the import with day `H` or more continue history from there (requests with day ≤ as_of include those accepted after the import, e.g. a new scan with day `H` is visible at `as_of=H`) | scan day H after import; as_of H
- [ ] 101. A reset removes the floor; an import of a stage-3 export has no floor and keeps the full history (C6) | reset then `as_of=0`; import of own export then `as_of=0`
- [ ] 102. A stage-1 export is still importable (stage-2 rule); the floor for it is unspecified (C6) | note only
- [ ] 103. A foreign or altered document → 422, nothing changes (R20); stage-3 documents also (truncated, altered requires) | requests
- [ ] 104. A response completed before a stage-3 export is repeated exactly; stage-3 exports round trip with equal state and equal later answers | rt test

## A starting policy (quality; the starting service defines `start_loss`)
- [ ] 105. The policy of §14 as changed in stage 2 applies with rule 3 including the new sentence: an upgrade is added only when rule 3 allows it; the version is the oldest that closes the exposure and that rule 3 allows; passed over when none | read
- [ ] 106. When a walk adds an upgrade, the list is walked again | read
- [ ] 107. When a walk adds nothing, the first exposure of the list that a set of its deployment's upgrades (allowed together) would close is taken; a set with the fewest upgrades is added; walk again; stop when none (C10) | read
- [ ] 108. No pass/fail for plan quality: a plan that is valid by rules 3 and 4 is never rejected for its choice; the worst quarter is for the tester's measurements | none

## Carried over from stage 2 (notes; first work items)
- [ ] 109. N1 plan time with 1229 freezes on each of 300 deployments (was 0.96 s) stays below 1 s, now with requirements | timing
- [ ] 110. N2 import of the hot-crane shape (was 6.2-9.2 s under load) stays below 10 s with history | timing
- [ ] 111. N3 dashboard: Act-first items jump to their row and say "8 of 120"; phone: filter and state counts above Act first; layout kept during a refresh from an error; age of numbers shown | not a rejection (nothing requires); counted in the three screen changes
- [ ] 112. Stage 1 carried: global lock, exception path rebuilds under the lock, log only grows (notes) | none

## Dashboard (unchanged requirements)
- [ ] 113. The stage-2 dashboard obligations (audit/stage-2.md, 94-115) hold unchanged: test ids, ops token only, no external host, 375 and 1280 px; if the page shows `via` or the day of history it must not break the layout | screenshots at both widths, realistic example from RUN.md
- [ ] 114. A first visitor reaches a filled example within five minutes from RUN.md alone (the example now includes requirements, so `via` is visible somewhere or noted) | RUN.md alone

## Carry over of earlier stages (re-checked with the new fields)
- [ ] 115. All stage-1 and stage-2 obligations hold with `requires` and `via` present: ecosystems, versions, same-version semantics, yanks, freezes, idempotency, restart, import, token rules, concurrency (50 in flight), kill and retry (R19), no 5xx | oracle at all four ecosystems
- [ ] 116. `GET /exposures?ecosystem=...&as_of=...` combine; `ecosystem` is filtered before `after` and `limit` (B9) | request
- [ ] 117. With `as_of`, `via` counts only releases accepted with day <= as_of (P12). Note: a scan of an unreleased version is `409 unknown_release` (section 8) and days never go back, so a deployment cannot run a version whose release comes later; the case reduces to: a release with requirements accepted on day 4 changes `via` of an as_of read only from the first scan on day >= 4 that runs it; `as_of 3` never shows it | scan day 4 of the new version after its release on day 4; read as_of 3 and 4 (corrected after reading section 8; tester's wording 'before any release of it exists' cannot occur)
- [ ] 118. After a SIGKILL (not only a clean restart) requirements, `via` and every `as_of` answer are unchanged, and a keyed release with `requires` replays exactly after it (added after tester's question; extends 84 and 16) | kill the container with SIGKILL under writers, compare many as_of reads, repeat the keyed release

## Ambiguities (readings, and the reading I audit against unless ruled otherwise)
C1. **Edges for top-level and `via`: listed or holding.** Quote: "A package a deployment runs is top-level when no other package the deployment runs requires it" and "following requirements between packages the deployment runs". "Requires" was defined as "the release of the version the deployment runs lists it"; "holds" as a separate property. Readings: (a) every listed requirement is an edge whether or not it holds (the range is not looked at); (b) only holding requirements are edges. Default (a): the text defines "requires" separately from "holds", and top-level is defined with "requires". Under (b) a broken requirement would make the required package top-level. A run of the same fleet differs only when a deployment runs a package outside the range some requirer lists.

C2. **Rule 3's new sentence.** Quote: "After a deployment's upgrades in a plan are carried out together, every requirement of an upgraded package holds, and so does every requirement on an upgraded package." Readings: (a) for each upgraded package U: all requirements listed by its new release hold, and for every package X the deployment runs after the plan, if X's release (new if upgraded) lists U, that requirement holds (U at its new version); (b) as (a) but "requirement on" only for requirers that are not themselves upgraded. Default (a). Consequences I will check: a requirement naming a package the deployment does not run cannot hold, so such an upgrade is not allowed; a requirement already violated before the plan does not matter unless it is a requirement of or on an upgraded package, in which case the set must repair it.

C3. **Rule 4's "set ... would close an open exposure".** Quote: "A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure." Readings: the set S is of one deployment, upgrades of packages without an upgrade in the plan; plan ∪ S must satisfy rule 3 for that deployment (requirements checked for the union) and slots (at most `slots` slots, joining chosen versions is free); "close an open exposure" means an exposure that the plan without S leaves open. If the plan takes `slots` slots, nothing is required. Default as stated. A set may contain extra upgrades that close nothing; I only need existence.

C4. **`as_of` text and checks.** Quote: "a day, an integer from 0 to the highest accepted `day`. Anything else is 422 validation_failed, checked after `limit` and `after`." Readings for text: canonical decimal (`0|[1-9][0-9]*`) only; leading zeros (`007`), `+1`, spaces, `1.0`, `1e2` → 422. Default as stated (same as I take `limit`). Order: token, caller, path id (404), then query; `deployment_id` 404 (stage 1 text) vs `as_of` 422: I take the stage-1 order "ids in the path / ids" before "value out of range" for `deployment_id` in the query only if the stage-1 service did so; I will compare with how `limit=0` plus an unknown `deployment_id` is answered and require `as_of` to behave exactly like `limit`. Repeated or empty `as_of` → 422 (R10).

C5. **Who may use `as_of`.** The text names "the operations team" in the introduction, but the endpoints are `GET /exposures` (team, ops), `GET /summary` (ops), `GET /deployments/{id}` (team own, ops), and "accepts `as_of` too". Default: every caller of those endpoints may use `as_of`; a team sees its own deployments' history only; the 404 for another team's deployment comes before the 422.

C6. **The floor after a stage-2 import.** Quote: "After such an import, `as_of` must also be at least the highest `day` the document records; earlier is 422." Readings: floor `H` = the highest accepted day in the document; stays at `H` when later requests raise the highest day; removed by reset or by an import of a stage-3 export; for an import of a stage-1 export nothing is said (a: floor too, history is missing as well; b: no floor, history before the import equals the imported state). Default: stage-2 import → floor H; stage-3 import and reset → none; stage-1 import: **ruling needed** (I will not fail either answer until ruled).

C7. **Old release bodies after the stage-2 import.** "The release record always shows `requires`" against "A response completed before the export is repeated exactly as it was". Reading: as Q7: the specific sentence wins; replays of keys completed before the export have no `requires` key (equal parsed JSON to the old body). Default.

C8. **The requirement record.** The only example is `{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}`. Readings: exactly those keys; the answer echoes the entries in request order with bounds as written; no `ecosystem` key (unnamed field → 422 as §4). `null` for `requires` → 422. Default as stated.

C9. **Cycles.** Nothing forbids releases requiring each other across versions (a 1.0 requires b, b 1.0 requires a). Default: allowed; both are not top-level when both run; `via` is `[]` for exposures that no top-level package reaches; a self-cycle through one release is impossible (obligation 7). Rule 3 with a cycle still holds as stated (requirements are checked, not resolved).

C10. **Starting policy details.** (a) The list of §14 (open exposures on in-window deployments that a newer released version closes) is built once at the start of each walk, ranked by weight on the plan's day, ties by lower `deployment_id`, lower `advisory_id`; "walk again" builds it again. (b) For a single upgrade "rule 3 allows" includes the requirement sentence and slots. (c) "a set with the fewest upgrades": ties between equal-size sets and between sets with different slot counts are not ordered by the text. I check validity only, not the choice. (d) "Stop when plan has `slots` upgrades" (stage 1) is now slots (stage 2). Tester builds `start_loss`; ties are the tester's ruling to ask for.

C11. **`via` order and form.** "Each is named by its package name, in package order, without repeats": sorted by plain string order (§3), names only (no ecosystem). Within one exposure all names are of one ecosystem, so no repeats can come from two ecosystems. Default.

C12. **Which release is "the release of the version the deployment runs".** The same version in any spelling (Q1): a deployment scanned with `2.0.0` runs the release stored as `2.0`. Records show the scan's text. Default.

C13. **History and the same day.** "after every request whose `day` was at most `as_of`": requests of the highest day keep arriving until a later day; a later request of the same day changes what `as_of=highest` shows. Default: the read always reflects every accepted request up to that moment with day ≤ as_of.

C14. **What counts as the highest accepted day for the check.** Rises only with a 200 or 201 (§3). A retry that replays an earlier response does not raise it; a `GET` does not raise it. After a stage-3 import: from the document; after stage-2 import: from the document (floor H and highest H at that moment).

C15. **Effect of a release's `requires` on already-held exposures.** None: exposure identity (R12/Q2) depends on advisory ranges only; `via` is derived. A scan that changes only `via` keeps the exposure.

## Sequences the rules together forbid from going wrong
- T1. Release `app 2.0` requiring `libz`; scan `app 2.0`, `libz 1.0`; exposure on libz shows `via ["app"]`; scan again without `app` → `via ["libz"]`; scan with `app` back → `["app"]`; exposure's `opened_day` stays the same through the first change and is new only if the exposure closed in between.
- T2. Cycle `a` ↔ `b` plus top-level `c → a`: `via` of a and b `["c"]`; remove `c` by scan → both `[]`; exposures stay.
- T3. The specification's example (libz/api/worker) with 3 slots; then yank `libz 1.1.0` → the plan must not use it; no plan closes the exposure.
- T4. Advisory published day 3, scan day 3 opens an exposure; scan day 5 moves out of range; `as_of=3,4` shows it, `as_of=5` not; a later scan on day 8 back in range → new exposure with `opened_day=8`; `as_of=6,7` empty, `as_of=8` shows it with new `fix_by`.
- T5. Same day: scan out of range and scan back in range on day 5 → new exposure with opened_day 5; `as_of=5` shows the new one.
- T6. Change on day 20 (criticality 2 → 5): `as_of=19` summary risk with criticality 2, `as_of=20` with 5, `GET /deployments/d1?as_of=19` shows the old criticality and windows.
- T7. Exploited flag day 9: `as_of=8` exploited false, weight ×1; `as_of=9` true, ×10; `exploited_open` counts follow; `overdue` by `as_of`.
- T8. `as_of` exactly at the highest day; one above → 422; after a request raises the day the same value is accepted; a stale refusal does not raise it.
- T9. A retry (same key) after later days never alters history; a refused stale request alters nothing; a restart in between.
- T10. Two requests on day 9 (a scan, then an advisory publication); `as_of=9` shows both; `as_of=8` neither.
- T11. Import of a stage-2 export taken at day 40: `as_of=39` 422, `40` ok (equals exports state); a scan on day 40 afterwards changes `as_of=40`; another reset removes the floor.
- T12. Import of a stage-3 export taken at day 40 with history: `as_of=0..40` equal to the exporting service's answers.
- T13. A deployment with windows not including the plan day and a freeze: with spare slots and a closable set the exposure may stay open (rule 4 silent for such deployments).
- T14. Two deployments: set closing needs the same `libz 1.1.0` upgrade on both (shared slot): a plan with 1 slot must close both when each deployment's set takes just that version (wren/heron/crane), and in `plain` takes 2 slots.
- T15. A set that can only be completed by upgrading a package that the deployment runs but which has no open exposure (api, worker in the example) must be included when slots allow.
- T16. A requirement on the upgraded package by a not-upgraded requirer outside the new range forbids the upgrade (so the exposure stays open) unless the requirer is upgraded too.
- T17. Upgrade to a release whose requirement names an unscanned package: forbidden; the same package scanned (even in another version): allowed iff inside range after the plan.
- T18. Page through `GET /exposures?as_of=...&limit=2&after=...` while new requests arrive: the pages stay consistent for `as_of` below the highest day.
- T19. `as_of=0` on a quarter of 180 days at full volume (all releases of 3000 published through the quarter): answers equal my replay and fit in 1 s.
- T20. Value exactly at a limit: 10 requirements (201) and 11 (422); `as_of` = highest day; `limit=500` with `as_of`; 64-character versions in requirement bounds (201) and 65 (422).
