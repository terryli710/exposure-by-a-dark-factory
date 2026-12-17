# Audit — stage 1 (read from the specification only; no tests, no code looked at)

Format: `- [ ] <n>. <obligation> | <how someone outside could see that it holds>`.
A line is marked `- [x] ... | <short hash>: <evidence>` only by the verdict.
`(A#)` after an obligation points to an ambiguity below.

## Obligations

### §1 rules, scope
- [ ] 1. A deployment runs exactly what its latest accepted scan listed; before any scan it runs nothing | GET /deployments/{id} after reset: `packages: []`, `last_scan_day: null`; after scans, equals last scan list
- [ ] 2. Nothing but a scan changes what a deployment runs (plan, change, token, release, advisory, exploited, restart, export/import of own export) | read the deployment before/after each of those requests; identical `packages`
- [ ] 3. A deployment is exposed to an advisory exactly while it runs the advisory's package at a version inside one of its ranges | compare GET /exposures with my own model after every request in a random sequence
- [ ] 4. A plan upgrades only deployments whose windows include the plan's day (day mod 7 ∈ windows, windows as of the plan) | check every upgrade of every plan against my model
- [ ] 5. A plan upgrades only packages the deployment runs | same
- [ ] 6. A plan upgrades only to a released version strictly newer than the one run | same; including a package whose newest release equals the run version (no upgrade)
- [ ] 7. A plan has at most `slots` upgrades | len(upgrades) <= slots, slots 0, 1, boundary
- [ ] 8. A plan has at most one upgrade per (deployment, package) | duplicates check
- [ ] 9. A plan has fewer than `slots` upgrades only when no further allowed upgrade would close an open exposure (A13) | for each plan with len < slots, search for any (deployment in window, package run, released newer v) with an open exposure on that package whose advisory ranges exclude v and no upgrade yet for the pair
- [ ] 10. An exposure's fix-by day is set when it opens and never changes | record fix_by on open; re-read after changes, exploited flag, later scans that keep it open, version change within range, restart, import
- [ ] 11. Days are integers and all arithmetic exact (A8) | very large day (> 2^53, > 2^63), fix_by = opened_day + n exactly, risk exact
- [ ] 12. Rules 1-5 hold under concurrent requests and retries | 50 parallel mixed requests then compare to model built from accepted requests
- [ ] 13. Scanning, installing, notifying are out of scope; teams and deployments all exist before referenced | no endpoint for them (nothing to check beyond absence)

### §2 delivery
- [ ] 14. Dockerfile builds; RUN.md has a command that builds and starts the service without manual setup | follow RUN.md from a fresh clone
- [ ] 15. Image started with `-e PORT=<port>` and a port mapping serves HTTP on that port | docker run with a port of my range
- [ ] 16. Healthy (GET /health 200) within 60 s of start, also after restart with full-size data | time to first 200
- [ ] 17. 2 vCPU / 3 GiB: runs inside `--cpus 2 --memory 3g` at full data volume without being killed | docker stats / exit code after full-size run
- [ ] 18. Up to 50 requests in flight are served correctly | 50 threads mixed, no 5xx, no wrong answers
- [ ] 19. Each request answers within 1 s (10 s for reset/import) at full volume | timings on full-size data (notes only if inside limit)
- [ ] 20. No outbound network at run time | container started with `--network none` (and port published through a bridge test) still works
- [ ] 21. State survives a container restart | stop/start, compare export and answers
- [ ] 22. State survives a kill with no shutdown (SIGKILL): every response already sent stays true | `docker kill -s KILL` immediately after each kind of acknowledged write; restart; compare
- [ ] 23. Data volume: 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment, 180 days all at once work (A9) | full-size comparison run

### §3 days, versions, ranges, names
- [ ] 24. Every state-changing request carries `day`, an integer >= 0; missing, negative, non-integer, string, bool, null → 422 | each endpoint with each bad day
- [ ] 25. The service takes the day from the request, never its own clock | requests with days far from wall clock work; summary day equals highest request day
- [ ] 26. `day` lower than the highest accepted → 409 stale_time and nothing changes | request with lower day on each of the 7 state-changing endpoints; state unchanged (export identical)
- [ ] 27. `day` equal to the highest accepted is accepted | equal-day request each endpoint
- [ ] 28. The highest accepted day rises only with 200/201 (a refusal with a higher day does not raise it; a replay does not either) | refused request with day 100 (e.g. 409 already_released), then request with day 50 succeeds; summary.day unchanged by refusals
- [ ] 29. After reset the highest accepted day is 0 | summary after reset: day 0; request day 0 accepted
- [ ] 30. Day d is in windows iff d mod 7 ∈ windows | plans on days 0..20 against deployments with each window
- [ ] 31. Version = three components, each 0-9 digits-1..9, no leading zero (`0` ok), nothing else; accepted: `0.0.0`, `999999999.999999999.999999999`; rejected → 422: `01.0.0`, `1.0`, `1.0.0.0`, `1.0.0-rc`, ` 1.0.0`, `1.0.0\n`, `1.0.0 `, `+1.0.0`, `-1.0.0`, `1.a.0`, `1.0.1234567890`, fullwidth/Arabic-Indic digits, empty, number, null | each place a version appears (releases, scans, ranges)
- [ ] 32. Versions compare numerically per component (`1.10.0` > `1.9.0`) | plan chooses 1.10.0 as newer than 1.9.0; range test with 1.10.0 vs fixed 1.9.0
- [ ] 33. Range membership: introduced null or v >= introduced; fixed null or v < fixed; both boundaries tested (v == introduced in; v == fixed out; null/null everything) | exposures open/closed at exact boundaries
- [ ] 34. When both bounds are versions, introduced must be older than fixed; equal or inverted → 422 | POST /advisories with introduced == fixed and introduced > fixed
- [ ] 35. Package name matches `^[a-z0-9][a-z0-9-]{0,63}$` (64 chars ok, 65 not; leading `-`, uppercase, `_`, `.`, trailing newline, empty rejected) | releases, advisories, scans
- [ ] 36. Ids match `^[A-Za-z0-9_.:-]{1,64}$` (team_id, deployment_id, advisory_id; 64 ok, 65 not; `/`, space, trailing newline rejected) | advisory_id on POST /advisories, ids in reset, `after`
- [ ] 37. Names and ids that give an order compare as strings character by character (codepoint: digits < upper < `_` < lower; `-`,`.`,`:` < digits; prefix before longer) | list order of exposures with ids like d1, d10, d2, D1, d-1, d.1, d_1, d:1, d1-x; package order in deployment record

### §4 runtime contract
- [ ] 38. GET /health → 200 without a token once ready | curl
- [ ] 39. Errors have shape `{"error":{"code","message"}}` with the status/code named in the specification (validation_failed 422, not_found 404, unauthenticated 401, forbidden 403, and the 409 codes) | every refusal checked for shape, string code, string message
- [ ] 40. Malformed JSON body, missing field, wrong type, out-of-range value → 422 validation_failed | per endpoint
- [ ] 41. A field not named for the body, or for an object inside it (range object, package entry, deployment/team entry in reset), → 422 | extra field at each level
- [ ] 42. Unknown id in a path → 404 not_found | unknown deployment_id, advisory_id
- [ ] 43. Check order, first failure wins: token (401), caller (403), path ids (404), body (422), repeated key (409 reuse / replay), stale_time (409), state (A6, A14) | for each adjacent pair a request that fails both; the earlier one answers
- [ ] 44. POST /_test/reset replaces all state with the body and returns 204 | reset then check everything is empty and new tokens work, old tokens 401
- [ ] 45. Reset body invalid → 422 and nothing changes (export identical before/after) | invalid variants: dup team_id, dup deployment_id, dup tokens (also across teams/feed/scanner/ops), empty id/token, criticality 0/6/"3"/3.5, windows empty/dup/7/-1/non-list, deployment with unknown team, missing feed_token/scanner_token/ops_token, extra field (A9)
- [ ] 46. After reset: highest day 0; no releases, advisories, scans, plans (also no idempotency keys, no held-token history, no exposures) | reuse of a key and of a once-held token after reset behaves as fresh

### §5 callers
- [ ] 47. Every endpoint except /health and /_test/* requires `Authorization: Bearer <token>`; missing or unknown token → 401 unauthenticated | each endpoint with none, wrong scheme, empty token, unknown token
- [ ] 48. A known token not allowed to make the call → 403 forbidden, per the caller table: feed (releases, advisories, exploited), scanner (scans), team (read own deployments and exposures), ops (plans, changes, tokens, reads of every deployment/exposure/advisory, summary) | full 4×N matrix, including team→GET /advisories, team→GET /summary, ops→POST /releases, feed→GET exposures
- [ ] 49. A team reading another team's deployment → 404 not_found, not 403 | GET /deployments/{other}; GET /exposures?deployment_id={other}
- [ ] 50. POST /tokens: body shape (A1), `{"token":{"team_id":..,"day":..}}` answer without repeating the token; 200 | request + response
- [ ] 51. POST /tokens unknown team → 404; token already held (by any caller, including own current, initial reset tokens, other roles' tokens) → 409 token_taken | each variant
- [ ] 52. A token that was held once and replaced stays taken forever (until reset) while no longer authenticating | feed T1→T2, then give T1 to anyone: 409; T1 as bearer: 401
- [ ] 53. After a new token the old one is unknown (401) and the new acts as that caller; other callers' tokens unaffected | before/after
- [ ] 54. New tokens for feed and for scanner work likewise (A1) | request + use
- [ ] 55. Body names exactly one selector (of role/team_id/feed/scanner as ruled) and nothing else; zero or several → 422 | variants

### §6 releases
- [ ] 56. POST /releases (feed) with package, version, day → 201 `{"release":{package,version,day}}` | request
- [ ] 57. Same package and version again → 409 already_released (different key, same or other day); other version or other package fine | request pairs
- [ ] 58. A package exists once it has a release: scan of an unreleased (package, version) → 409 unknown_release | scan before/after the release
- [ ] 59. Release validation (package name, version, day, extra field, missing field) → 422 | variants

### §7 advisories
- [ ] 60. POST /advisories (feed) → 201 `{"advisory":{advisory_id,package,ranges,severity,likelihood,published_day = request day,exploited_day:null}}`; ranges echoed as given | request
- [ ] 61. ranges has 1 to 10 entries (0, 11 → 422; 10 ok); each is an object with `introduced` and `fixed` (version or null) (A11) | variants
- [ ] 62. severity integer 0..100, likelihood integer 0..1000 (−1, 101 / 1001, string, float, bool → 422) (A7) | boundaries
- [ ] 63. The package need not have a release yet | advisory for never-released package → 201
- [ ] 64. A known advisory_id → 409 already_exists, state unchanged | second post with new key
- [ ] 65. Publishing opens an exposure for every deployment that currently runs the package inside a range, opened_day = advisory's day; none for deployments not in range | publish after scans, compare exposures
- [ ] 66. POST /advisories/{id}/exploited (feed) with day → 200 `{"advisory":{...,"exploited_day":day}}` | request
- [ ] 67. Already flagged → 409 already_exploited; unknown advisory → 404 | requests
- [ ] 68. GET /advisories/{id} (ops) → `{"advisory":{...}}` with current exploited_day; unknown → 404; team/feed/scanner → 403 | requests

### §8 deployments, scans, changes
- [ ] 69. POST /deployments/{id}/scans (scanner) → 200 `{"deployment":{...}}` | request
- [ ] 70. The list replaces everything run; empty list → runs nothing | scan A,B then scan A: B gone; scan []: none
- [ ] 71. A package listed twice → 422 (even with different versions) | request
- [ ] 72. A package/version not released → 409 unknown_release and the scan is not applied at all (no partial replace, last_scan_day unchanged, exposures unchanged) | scan with one good one bad entry
- [ ] 73. GET /deployments/{id} (team own, ops): shape `{deployment_id, team_id, criticality, windows, packages[{package,version}], last_scan_day}` | request
- [ ] 74. `packages` in package order (string order of package name) regardless of scan order | scan [zz, aa, m1, m-1]
- [ ] 75. last_scan_day is the day of the latest accepted scan (including a scan with the same list), null before | scans on days 4, 9
- [ ] 76. Unknown deployment in path of scan/change/GET → 404; scanner/feed GET → 403 | requests
- [ ] 77. POST /deployments/{id}/changes (ops): day and at least one of criticality, windows, each validated as in §4 (criticality 1..5 int, windows non-empty distinct 0..6) → 200 `{"deployment":{...}}`; neither field → 422 | variants
- [ ] 78. From the change's day on the deployment record, weights and later plans use the new values | GET after change; summary risk; plan on a day inside only the new windows includes it, one inside only the old windows does not
- [ ] 79. A change does not move the fix-by day of an open exposure | exposure fix_by before/after
- [ ] 80. A change that omits one field keeps the other | change only criticality, windows intact, and reverse

### §9 exposures
- [ ] 81. Opens on the day rule 2 starts to hold: scan day (request day) when a scan makes it hold; advisory's day when publication makes it hold | open via both routes, check opened_day
- [ ] 82. Closes on the day it stops holding: a scan that drops the package or moves it outside every range removes it from GET /exposures and from the summary | scan, read
- [ ] 83. Closed then holding again = a new exposure (new opened_day, fix_by recomputed) (A12) | open d1, close d5, reopen d8: opened_day 8
- [ ] 84. A scan that changes the version but stays inside a range of the advisory keeps the same exposure (same opened_day, fix_by) and shows the new version (A12) | scan 1.0.0 → 1.1.0 inside [1.0.0, 1.2.0)
- [ ] 85. Exposure object fields: deployment_id, advisory_id, package, version (version run now), opened_day, fix_by, exploited, overdue | shape
- [ ] 86. fix_by = opened_day + 7 (severity ≥ 90), +30 (70..89), +90 (40..69), +180 (<40); boundaries 100, 90, 89, 70, 69, 40, 39, 0 | publish advisories of each severity
- [ ] 87. exploited is true once the advisory has an exploited_day (also for exposures already open and opened later) | flag then read old and new exposures
- [ ] 88. overdue is true iff highest accepted day > fix_by (== fix_by false; fix_by+1 true); moves with the highest day, also when advanced by an unrelated request | day sweep
- [ ] 89. GET /exposures → `{"exposures":[...],"has_more":bool}`: open exposures in deployment_id order, then advisory_id (string order, tuple order not joined-string order) | ids d1 / d1-x / d1.y with advisories
- [ ] 90. A team sees only its own deployments' exposures; ops sees all; feed/scanner 403 | per caller
- [ ] 91. `deployment_id` query: only that deployment's; unknown or another team's (to a team) → 404; known with none open → empty list | variants
- [ ] 92. `limit` 1..500 default 100; 0, 501, -1, abc, 1.5, empty → 422 | variants; default length 100 with 150 exposures
- [ ] 93. `after` = `<deployment_id>/<advisory_id>`: list continues with exposures sorting strictly after it (the pair need not exist); not two ids joined by one `/` (no slash, two slashes, empty part, bad chars, >64) → 422 | variants
- [ ] 94. has_more true iff more exposures exist after the returned page (exactly `limit` left → false) | pages of size k walk the same sequence as one big page; last page false
- [ ] 95. Paging while exposures change between pages stays correct (ones after the cursor appear, ones before do not) | interleave scans and pages

### §10 plans
- [ ] 96. POST /plans (ops) → 201 `{"plan":{day,slots,upgrades:[{deployment_id,package,version}]}}` | request
- [ ] 97. `slots` integer 0..1000 (−1, 1001, string, float → 422); 0 gives no upgrades | boundaries
- [ ] 98. One plan per day: second plan for a day that has one → 409 already_planned (even with other slots or after other requests that day) | requests
- [ ] 99. A plan changes nothing a deployment runs | read deployments, exposures after plan
- [ ] 100. Plan uses windows/criticality after any change already accepted | change then plan
- [ ] 101. An empty fleet or nothing to upgrade → 201 with `upgrades: []` | request
- [ ] 102. A plan's upgrade closes an exposure iff the advisory's ranges do not contain the upgrade version (used in rule 4 oracle) | oracle
- [ ] 103. After the upgrades are carried out by scan, the exposures that the plan's versions close are closed, with day of the scan as closing day | scan results of plan, exposures

### §11 risk, summary
- [ ] 104. weight = criticality × severity × (10 if exploited_day ≤ d else 1) × (5 if d > fix_by else 1), criticality as of day d | summary risk against my model
- [ ] 105. GET /summary (ops) `{"day","open_exposures","overdue","exploited_open","risk"}` as of the highest accepted day; others 403 | request; day 0 after reset all zero
- [ ] 106. exploited_open counts open exposures with exploited true; overdue counts those past fix_by; risk exact integer sum | compare
- [ ] 107. Summary changes when only the day advances (overdue flips, ×5 applies) | unrelated request with larger day

### §12 retries
- [ ] 108. The seven POST endpoints require Idempotency-Key of 1..200 chars; missing, empty or >200 → 422 (A6) | variants; 200 ok, 201 not
- [ ] 109. GETs, /health and /_test endpoints do not require it | requests
- [ ] 110. Same key + same body → first response again, status and body, no second effect (no second release, advisory, scan, change, plan, token) | replay each endpoint, compare export
- [ ] 111. That includes a first response that was a refusal (409 etc.), returned again even if state now would allow it (A4) | scan unknown_release, release, replay → still 409
- [ ] 112. Same key with a different body or on a different path → 409 idempotency_key_reuse, nothing changes (A5) | variants
- [ ] 113. Keys are scoped to the caller, not its token: a caller keeps its keys after getting a new token; different callers may use the same key independently | feed key K, token change, replay K; scanner uses K for something else
- [ ] 114. A repeat is recognised before stale_time: a retry of an earlier request still returns its first response even when its day is now lower than the highest | replay after higher day
- [ ] 115. A repeat is recognised after container restart (also after SIGKILL) | restart, replay
- [ ] 116. Concurrent identical requests (same key, same body) produce one effect and the same response for all | 20 parallel identical POSTs
- [ ] 117. Concurrent requests with different keys on the same unique thing (same release, same plan day, same advisory, same new token) → exactly one success | parallel

### §13 state transfer
- [ ] 118. GET /_test/export returns a JSON document holding teams, deployments, tokens (incl. replaced ones), releases, advisories, scans, changes, exposures, plans, highest day, completed responses | export, inspect it is JSON; behaviour test below
- [ ] 119. POST /_test/import of that document → 204; afterwards the service behaves as the exporter would have (all reads, replays of keys, held-token history, stale boundary, exposures' opened_day/fix_by) | export from run A, import into fresh/reset service B, apply same continuation to both, compare
- [ ] 120. Import of a document the service did not produce (garbage, `{}`, `[]`, wrong types, truncated) → 422 and nothing changes | export-compare before/after
- [ ] 121. Export/import need no token and are within the time limits at full size (export 1 s, import 10 s) | timings at full volume

- [ ] 125. Under 50 parallel requests with mixed days, every refused one is exactly stale_time (or its own refusal) and changes nothing, and the highest day ends at the highest day of an accepted request (from tester; follows from 12, 26, 28) | parallel burst then summary.day and export compare against the accepted subset
- [ ] 126. After a SIGKILL in the middle of parallel writers, retrying an unanswered request with its original key gives the request's first outcome (e.g. 201), never 409 already_released/already_exists: effect and key record are stored together (from tester; §2 "every response sent stays true" + §12 repeat recognised after a restart) | 8 writers, kill -9 mid-burst, retry every request with its key: each is either a recorded replay or a fresh success, and no effect appears twice
- [ ] 127. A reset body, a truncated export and other documents the service did not produce are rejected by import with 422 and change nothing (from tester; §13; sharpens 120) | import(reset body), import(export[:n])

### §14
- [ ] 122. The starting policy is a suggestion, not a requirement; decision quality is measured by the simulator (not by the auditor) | n/a — no obligation beyond rules 3/4; note only

### Delivery quality
- [ ] 123. A stranger following only RUN.md gets a running service on a chosen port | follow RUN.md verbatim with port from my range
- [ ] 124. No screen is required at stage 1 (only HTTP API) | none; screenshots section of the verdict says "no screen"

## Ambiguities (readings, and the reading I will audit against unless ruled otherwise)

- **A1 POST /tokens body.** "The body names exactly one of `role`, `feed` or `scanner`, and `team_id`" contradicts the example `{"team_id","token","day"}`. Readings: (a) exactly one of the keys `team_id` / `feed` / `scanner` (the `role` is a slip), with `feed`/`scanner` taking `true`; (b) a `role` key ("feed"|"scanner"|"team") plus `team_id` for a team; (c) `feed`/`scanner` carry a value of another kind. Also the answer for feed/scanner is unspecified (`{"token":{"feed":true,"day":12}}`?). I will audit the team form (certain) strictly and the feed/scanner form per lead's ruling.
- **A2 `windows` order.** Stored and echoed as given, or sorted ascending? (reset, change, deployment record). I'll accept either only if lead rules; default audit: as given.
- **A3 Order of `upgrades` in a plan** is not specified (policy order is by weight). Default audit: compare as a set; must be deterministic and identical on replay.
- **A4 Which responses an idempotency key remembers.** "That includes a first response that was a refusal." Readings: (a) every response that passed token, caller, path and body checks (409s, stale_time and successes); 401/403/404-path/422 are not remembered, so a key first used with an invalid body can be used again with a valid one; (b) every response including 401/403/422/404, so reuse with a different body is then 409 idempotency_key_reuse. Default audit: (a).
- **A5 "same body".** Byte-equal, or equal as parsed JSON (key order, whitespace, `5` vs `5.0`)? Default audit: equal parsed JSON ignoring key order and whitespace; types distinguished.
- **A6 Idempotency-Key checks.** (i) Where does a missing/invalid key sit in the order: with the body step (after path ids) — default — or right after the caller check? (ii) which characters are valid in a 1..200-character key? Default audit: only length 1..200 of printable ASCII matters.
- **A7 Integer typing.** Is `75.0` / `1e2` an integer? Is `true`? Default audit: only JSON integers; floats (even integral) and booleans → 422.
- **A8 Upper bound of `day`** (and of any integer): only "0 or more" is stated and "all arithmetic exact". Default audit: any non-negative integer, including > 2^63, accepted and computed exactly (fix_by, risk).
- **A9 Reset validation details.** Ids in a reset must match §3's id pattern? token charset/length? empty `teams`/`deployments` lists allowed? Are the volume limits (20 teams … 180 days) enforced with 422 or only a promise? Do reset's feed/scanner/ops tokens have to differ from each other and from team tokens ("tokens are unique")? Does reset clear the idempotency keys and held-token history? Default audit: pattern enforced, tokens any non-empty string, all unique across roles, empty lists allowed, volumes not enforced, everything cleared.
- **A10 Query parameters.** Unknown query parameters, repeated ones, or empty `limit=`/`after=`/`deployment_id=`: ignore or 422? Default audit: not tested as a failure; empty/repeated value of a known parameter → 422.
- **A11 Range objects.** Is a range missing the `introduced` or `fixed` key (instead of null) a missing field → 422? Default audit: yes, 422.
- **A12 Exposure identity.** (a) A scan that moves a version but stays inside a range never stopped holding: same exposure, same opened_day/fix_by, new `version`. (b) Close and reopen on the same day (scan removes the package, later scan the same day adds it back) is a new exposure with opened_day = that day. Default audit: both as stated.
- **A13 Rule 4.** "no further upgrade allowed by 3 would close an open exposure": I read it as: for every (deployment in window, package it runs) without an upgrade in the plan, there is no released newer version v such that some open exposure of that deployment on that package has an advisory whose ranges exclude v. A plan may also contain upgrades that close nothing, or that close one exposure and open another (rule 3 allows them) — not a rule violation; only decision quality. A plan with len < slots and one such (deployment, package) left over is a violation. Please confirm.
- **A14 Order among several state failures** (e.g. POST /tokens unknown team vs token_taken; scan: 422 duplicate vs 409 unknown_release). Default audit: body errors (422) first, then the state errors in the order the sentences are written (unknown team 404 before token_taken).
- **A15 Time limit of GET /_test/export.** The 10 s extension is named for reset and import only; export falls under 1 s. Default audit: export must answer in 1 s at full volume.
- **A16 Authorization header** parsing: scheme case, number of spaces, token with spaces. Default audit: `Bearer` exact, one space, token = rest; anything else 401.
- **A17 Unknown routes / wrong methods**: 404 / 405 with the error shape? Default audit: not a failure unless 5xx.
- **A18 `last_scan_day` after a scan with an unchanged list** (updates to that scan's day). Default audit: yes.

## Sequences the rules together forbid from going wrong

- S1. scan → 409 unknown_release; release published; same key same body → still the first 409; new key → 200.
- S2. scan X on day 5; scan Y on day 9; replay X's key on day 9 → X's first 200 body (old deployment record), state still Y, no change to the highest day.
- S3. same key different body / other path (also another deployment id in the path) → 409 idempotency_key_reuse; no effect.
- S4. open exposure day 1; scan removing it day 5; scan re-adding it day 8 → opened_day 8, fix_by recomputed; also remove and re-add on the same day.
- S5. version bump inside the range keeps opened_day/fix_by; bump out and back in is a new exposure.
- S6. advisory with overlapping/adjacent ranges ([a,b),[b,c), duplicates, null/null): one exposure per deployment and advisory.
- S7. range boundaries: v == introduced (in), v == fixed (out), null ends.
- S8. overdue boundary at day == fix_by, fix_by+1, advanced by an unrelated request (release with a later day); summary agrees.
- S9. exploited flag after exposures are open, and an advisory flagged the same day it is published; weights ×10 from exploited_day on.
- S10. change criticality/windows on the day of an existing plan; plan before the change on the same day stays as sent; a plan after uses new windows; fix_by unchanged.
- S11. window arithmetic: day 7, 14 (mod 0), 6, 13; day 0.
- S12. 20 parallel POST /plans for one day, different keys → exactly one 201; same key → all identical 201.
- S13. parallel POST /tokens giving the same new token to two callers → one 200, one 409; token cycle T1→T2→T1 → 409; T1 as bearer 401.
- S14. kill -9 immediately after each kind of write and restart: export identical, key replays identical.
- S15. export → more requests → import → continue; compare to a second service that never saw the extra requests.
- S16. ids with prefix/punctuation (d1, d1-x, d1.y, d1_z, D1, d10, d2) paged with limit 1,2,3 and `after` at every position and at pairs that don't exist.
- S17. refused request with a high day, then a lower valid one (highest day must not have risen).
- S18. slots = exactly the number of closable (deployment, package) pairs, one less, one more, 0, 1000.
- S19. two advisories on one (deployment, package) needing different versions: still one upgrade per pair; plan never lists a pair twice.
- S20. a scan carrying out a plan (new versions) at the plan day, same day as new advisory; exposure open/close days.
- S21. full size: 20 teams, 300 deployments × 30 packages, 100 packages, 3,000 releases, 600 advisories, 180 days of plans/scans/changes with random mix, model comparison on exposures (all pages), summary, deployments, advisories, plan rule checks, restart in the middle, export/import in the middle.
- S22. Order-of-checks pairs: bad token + forbidden; forbidden + unknown path; unknown path + bad body; bad body + key reuse; key reuse + stale; stale + state error; replay with lower day.
