# Audit — stage 2 (read from the specification only; no tests, no code looked at)

Format: `- [ ] <n>. <obligation> | <how someone outside could see that it holds>`.
A line is marked `- [x] ... | <short hash>: <evidence>` only by the verdict.
`(B#)` points to an ambiguity below. Stage-1 obligations (audit/stage-1.md, 1-127) and rulings R1-R20 continue; they are re-checked with the ecosystem field present, and the sections below add the new ones.
Order of the plan below: ecosystems, versions (plain, wren, heron, crane), plans/slots, yanks, freezes, import of stage 1, dashboard, delivery.

## Ecosystems
- [ ] 1. `ecosystem` is optional on a release, on an advisory and on each scan entry; absent means `plain` | request with and without; read back
- [ ] 2. Any ecosystem value other than `plain`, `wren`, `heron`, `crane` → 422 validation_failed (`"Heron"`, `""`, `null`, number, list, `"plain "`) (B2) | each of the three bodies and `GET /exposures?ecosystem=`, yank, 
- [ ] 3. A package is (ecosystem, name): the same name in two ecosystems is two packages with their own releases (same version text may be released in each) | release `libz 1.0` in heron and crane: both 201; second heron one 409
- [ ] 4. A package's advisories are its own: an advisory on `wren libz` never touches `crane libz` nor `plain libz` | publish, read exposures of a deployment that runs several of them
- [ ] 5. A deployment may run both `wren libz` and `crane libz` at once; a scan listing the same (ecosystem, package) twice is 422 even with different versions, `plain` written and omitted counting as the same package; the same name in two ecosystems is not a duplicate | scans
- [ ] 6. A scan entry naming a version never released in ITS ecosystem → 409 unknown_release (released in another ecosystem does not count), scan not applied at all | scan with one good, one bad entry
- [ ] 7. Every record naming a package carries `ecosystem` beside it, also for `plain`: release, yank, advisory, deployment `packages[]`, exposure, plan `upgrades[]` (B1) | read every kind of response
- [ ] 8. A deployment's `packages` are in order of ecosystem name, then package name, each as strings (codepoint order; `crane` < `heron` < `plain` < `wren`; names `a-b` vs `a`, `a1`, `a-`) | scan in reverse order
- [ ] 9. `GET /exposures?ecosystem=E` returns only exposures of packages of E; other value, empty, repeated → 422; with `limit`, `after`, `deployment_id` the filter applies first (has_more and paging follow the filtered list) (B9) | pages of filtered list vs filtered full list
- [ ] 10. Advisory ids stay unique across ecosystems (second advisory with a known id in another ecosystem → 409 already_exists) (B8) | request
- [ ] 11. Exposure ordering and `after` are unchanged (deployment_id, then advisory_id) | paging with several ecosystems

## Versions: general
- [ ] 12. A version is validated against the ecosystem of its package: a release, a range bound, a scan entry, a yank | each place with a wrong-ecosystem text (`1.0.0-rc.1` as plain → 422; `1!2.0` as wren → 422)
- [ ] 13. A version text longer than 64 characters → 422; exactly 64 valid characters ok (B7) | per ecosystem, valid shapes at 64 and 65
- [ ] 14. Not a string (number, null, list, object, bool) where a version is expected → 422 | each place
- [ ] 15. "Same version" = neither is older; release uniqueness uses it: releasing `2.0` and `2.0.0` (heron), `1.0.0+a` and `1.0.0+b` (wren), `1.2` and `1.2-0` and `0:1.2` and `1.02` (crane) → 409 already_released on the second (B3) | pairs
- [ ] 16. Scan accepts a text that is the same version as a released one (scan `2.0.0` when `2.0` released) | scan; no unknown_release
- [ ] 17. Records keep the text as written: release as released, ranges as published, deployment `packages[].version` and exposure `version` as the LATEST SCAN wrote them (also when only the text of an equal version changes, the exposure stays the same and shows the new text), upgrade as the plan wrote it = the release as released | each readback
- [ ] 18. A yank, an upgrade and a replayed response name the release as released | yank `2.0.0` of `2.0` answer says `2.0`
- [ ] 19. Range bounds are in the advisory's ecosystem; `introduced` null or v >= introduced and `fixed` null or v < fixed using the ecosystem order; both versions and introduced not older than fixed (equal or inverted, also by "same version" not by text) → 422 | each ecosystem, boundaries
- [ ] 20. Stage-1 format applied to `plain` unchanged: `1.0`, `1.0.0-rc.1`, `01.0.0` are 422 as plain; `1.10.0` newer than `1.9.0` | table

## wren
- [ ] 21. Accepted: `1.4.0`, `1.4.0-rc.2`, `1.4.0+exp.7`, `1.4.0-rc.2+exp.7`, `0.0.0`, `999999999.999999999.999999999-x`, identifiers with `-` (`1.0.0-a-b`, `1.0.0-`+`-` alone is an identifier `-`), build identifiers all digits with leading zeros `1.0.0+001` (B6) | each
- [ ] 22. Rejected: `1.4`, `1.4.0.0`, leading zero in MAJOR/MINOR/PATCH, `1.4.0-`, `1.4.0+`, `1.4.0-rc..2`, `1.4.0-rc.`, `1.4.0-.rc`, `1.4.0-rc_2`, space, newline, non-ASCII, `v1.4.0`, numeric pre-release identifier with leading zero (`-01`) or over 9 digits (`-1234567890`), uppercase allowed (`-RC.1` is valid), build with empty identifier | each, in release, range, scan
- [ ] 23. Order rule 1: MAJOR.MINOR.PATCH as numbers | pairs
- [ ] 24. Rule 2: a version without a pre-release is newer than one with (`1.0.0` > `1.0.0-zzz`) | pair
- [ ] 25. Rule 3: pre-releases compare identifier by identifier: numeric vs numeric as numbers (`rc.10` > `rc.2`), alphanumeric vs alphanumeric as strings (codepoint: `-` < digits < `A-Z` < `a-z`; `RC` < `rc`), and a NUMERIC identifier is NEWER than an alphanumeric one (`1.0.0-1` > `1.0.0-a`: reverse of common practice, B6); a prefix is older than the longer one (`rc` < `rc.1`; `1.0.0-1` < `1.0.0-1.0`) | pair table through release/plan/ranges
- [ ] 26. Rule 4: build metadata is ignored in every comparison, including equal versions with different build texts (`1.0.0+a` same as `1.0.0+b`, not older) and in ranges (`introduced: 1.0.0+x` includes `1.0.0`) | pairs

## heron
- [ ] 27. Accepted: `2.0`, `1.4.2`, `1!0.3`, `0!1`, `2.0rc1`, `2.0a1`, `2.0b0`, `2.0.post3`, `3.1.dev0`, `1.2.3.4.5`, `1` (one component) (B6) | each
- [ ] 28. Rejected: six release components, empty epoch (`!1`), non-number epoch, leading zeros (`01.0`, `1.00`, `0!01`, `2.0rc01`), a suffix without a number (`2.0rc`, `2.0.post`), two suffixes (`2.0rc1.post1`, `2.0a1.dev0`), uppercase (`2.0RC1`, `2.0.POST3`), `2.0.0.`, `2..0`, `v2.0`, `2.0-1`, `2.0+local`, `2.0.rc1`, `2.0post3` | each
- [ ] 29. Order: epoch first as a number (`1!0.1` > `9.9`) | pair
- [ ] 30. Release part compared component by component as numbers, the shorter taken as followed by zeros: `2.0` same version as `2.0.0` and `2.0.0.0.0`, `1.10` > `1.9` | pairs; release uniqueness uses it
- [ ] 31. Suffix order `.dev` < `a` < `b` < `rc` < none < `.post`, all with the same release; same kind by their number (`rc2` < `rc10`) | chain `3.1.dev0 < 3.1a0 < 3.1b0 < 3.1rc0 < 3.1 < 3.1.post0`
- [ ] 32. Suffix compares after release equality with zero-padding (`2.0.0rc1` same as `2.0rc1`; `2.0rc1` older than `2.0.0`) and after the epoch (`1!1.0.dev0` > `0!9.9.post9`) | pairs

## crane
- [ ] 33. Accepted: `1.2`, `1.2-3`, `2:0.9~rc1-1`, `1.10+dfsg.1`, `1.2-abc` (revision need not start with a digit), `0:1`, `1.0~`, `1.0-~`, `1.02` (digit runs may have leading zeros) (B6) | each
- [ ] 34. Rejected: upstream not starting with a digit (`a1.2`, `.1`, `~1`), empty upstream (`1:` , `1:-2`), empty revision (`1.2-`), a second `-` (`1.2-3-4`), a character outside `0-9 A-Z a-z . + ~` (`1.2_3`, space), a digit run longer than 9 (`1.1234567890`, in the revision too), epoch not a number or with leading zero (`01:1`, `a:1`), empty epoch (`:1`) | each
- [ ] 35. Epoch compared first as a number; a missing epoch is 0 (`0:1.2` same as `1.2`); a missing revision is `0` (`1.2` same as `1.2-0`) | pairs
- [ ] 36. Parts split into alternating runs (non-digits possibly empty, digits possibly empty); digit runs compared as numbers (`1.02` same as `1.2`, `1.10` > `1.9`), an empty digit run is 0 | pairs
- [ ] 37. Non-digit runs character by character with order `~` < end of the run < letters < `.` < `+` (`1.0~rc1` < `1.0`; `1.0` < `1.0a` < `1.0.`... (check: `1.0` vs `1.0a`: end-of-run < letter) `1.0a` < `1.0.1`? compare per runs) ; letters as strings (`B` < `a`) | pair table computed by my own function
- [ ] 38. `~` chains: `1.0~~` < `1.0~` < `1.0` | chain
- [ ] 39. Revisions compare like parts after the upstream parts, only when the upstream parts are equal | `1.0-2` < `1.0-10`, `1.1-1` > `1.0-9`

## Plans (slots)
- [ ] 40. Plan upgrades of one `wren`/`heron`/`crane` package to the same version share one slot across any number of deployments; different versions of that package take a slot each; a different package (also the same name in another ecosystem) its own | plan with 3 deployments on `heron libz 2.0`, another on `2.1`, one `crane libz 2.0` = 3 slots
- [ ] 41. Each upgrade of a `plain` package takes its own slot (even the same package to the same version on two deployments) | slots 2 with 3 plain candidates → 2 upgrades
- [ ] 42. Slots used = number of distinct (ecosystem, package, same-version class) among non-plain upgrades + number of plain upgrades; never more than `slots` | my own count on every plan
- [ ] 43. At most one upgrade per (deployment, ecosystem, package) | duplicates check
- [ ] 44. Rule 3: plan day in the deployment's windows, package run (in that ecosystem), target released, not yanked, strictly newer in the ecosystem's order (not merely different text), deployment not frozen on the plan's day | every upgrade of every plan against my model
- [ ] 45. Rule 4 with slots: a plan using fewer than `slots` slots leaves no (deployment in window and not frozen, package run) without an upgrade that has a released, unyanked, newer version outside every range of at least one open exposure of it. A zero-cost join to an already chosen version also counts (B10) | oracle check on every plan with spare slots, incl. ecosystem packages, yanks, freezes
- [ ] 46. A plan using exactly `slots` slots may leave closable pairs (rule 4 is silent) | n/a: not a violation (B10)
- [ ] 47. An upgrade closes an exposure iff the advisory's ranges (in the advisory's ecosystem order) do not contain the target version | plan rule 4 oracle and exposures after carrying out the plan by scan
- [ ] 48. `upgrades[]` carry deployment_id, ecosystem, package, version (as released) | shape; unchanged `slots`, `day`
- [ ] 49. One plan per day, slots 0..1000 as before; slots 0 → no upgrades (a shared version still needs one slot) | requests
- [ ] 50. A plan changes nothing a deployment runs | read before/after

## Yanks
- [ ] 51. POST /yanks (feed only; others 403, no token 401) with ecosystem (optional), package, version, day → 200 `{"yank":{ecosystem,package,version as released,day}}` | request
- [ ] 52. `version` is matched as same version, not text (`2.0.0` yanks released `2.0`; build metadata ignored for wren) | request; answer says the released text
- [ ] 53. Not released (version or package or ecosystem) → 409 unknown_release (not 404, not 422 when well formed) | variants
- [ ] 54. Already yanked (also via an equal-text-different spelling) → 409 already_yanked | second yank with new key, equal spelling
- [ ] 55. Yank validation: body fields exactly ecosystem/package/version/day; wrong shapes, bad version, missing day, extra field → 422 | variants
- [ ] 56. Idempotency-Key required (1..200) and §12 replay/reuse/stale-before-repeat semantics apply to /yanks; a refused yank (409) replays as refused | variants
- [ ] 57. Order: token, caller, body, key, stale_time, then unknown_release before already_yanked (B12) | pairs
- [ ] 58. From the yank on, no plan upgrades to the yanked release; a plan earlier is unchanged; a plan the same day after the yank excludes it (and a plan on the same day before the yank was one per day anyway) | yank then plan on the same day
- [ ] 59. A yanked release is still released: a scan may report it (200), releasing it again is 409 already_released, a deployment already running it keeps it and its exposures | scan, release, exposures
- [ ] 60. A yank with a day sets/raises the highest day like any 200; a stale yank → 409 stale_time and nothing changes | request
- [ ] 61. When the only closing release is yanked, the exposure stays open and the plan does not use it (and may be shorter than slots) | oracle

## Freezes
- [ ] 62. POST /freezes (team for its own deployments, ops) body exactly deployment_id, from, until, day → 201 `{"freeze":{deployment_id,from,until,day}}`; feed/scanner 403 | request
- [ ] 63. `from` >= day and `until` >= from (integers, no upper bound R8); `from` < day, `until` < from, non-integers, negatives, strings, bool, null, missing, extra field → 422 | boundaries: from == day ok, until == from ok
- [ ] 64. Unknown deployment → 404; another team's deployment to a team → 404 not_found (not 403); ops any | requests; (B13) its place in the order (after stale_time as a state error)
- [ ] 65. Idempotency-Key required; replay/reuse/refusal semantics as §12 (a 404 here is a state refusal and is remembered, R4) | variants
- [ ] 66. A deployment is frozen on every day from..until inclusive of each of its freezes; a plan on such a day has no upgrade of it, whatever its windows; on days outside it plans normally | plans on from-1, from, until, until+1
- [ ] 67. Several freezes (overlapping, adjacent, identical) all accepted (201 each, new keys); frozen on the union | freezes then plans
- [ ] 68. A freeze of one deployment does not stop another's upgrades; its other deployments' slots can be used by others | plan
- [ ] 69. A freeze created on day d with from <= plan day already planned does not change that plan (one plan per day, plans don't change) | order
- [ ] 70. Freeze affects only plans: records, exposures, summary, scans unchanged | read before/after
- [ ] 71. A stale freeze (day lower than highest) → 409 stale_time, changes nothing; accepted freeze raises the highest day | request
- [ ] 72. A team cannot see/learn about another team's deployments through freezes (same 404 as non-existing) | unknown vs other team, identical answers

## Import of a stage-1 export
- [ ] 73. POST /_test/import accepts a document exported by the stage-1 service (c7e3534): 204; every package `plain`; day, plans (already_planned for planned days), exposures with opened_day/fix_by, deployments, tokens incl. replaced ones (token_taken), idempotency records, releases, advisories, scans, changes | export from a stage-1 container, import into stage 2, continue with identical requests in both and compare answers (B15)
- [ ] 74. A response completed before the export is repeated exactly as it was (status and body, byte-equal parsed: stage-1 bodies without an `ecosystem` key stay without it) when the same key and body are sent; a key with another body → 409 idempotency_key_reuse (B1, B15) | replay of every endpoint kind
- [ ] 75. After the import, new reads show `ecosystem: plain` on all records; new requests may use other ecosystems; a plain package and the same name in `wren` coexist | read; release
- [ ] 76. The quarter continues: stale_time boundary equals the exported highest day; summary equals the stage-1 summary at the export | request
- [ ] 77. A garbage or truncated stage-1 document, a stage-1 export with changed bytes, a reset body, `{}`, `[]` → 422 and nothing changes (R20) | import then compare export
- [ ] 78. A stage-2 export imports into a stage-2 service (with ecosystems, yanks, freezes) and behaves as the exporter: yanks and freezes keep working, replays of /yanks and /freezes keys | run A -> export -> import into B -> same continuation
- [ ] 79. Import at full size within 10 s; export within 1 s (R15) | timings
- [ ] 80. Import leaves nothing of the previous state | import into a service with other state

## Retries and state (stage-1 carry over)
- [ ] 81. §12 key rules cover nine POST endpoints (adds /yanks and /freezes); keys scoped to the caller; stale replays | each endpoint
- [ ] 82. Restart/SIGKILL keeps ecosystems, yanks, freezes and keys; retry of an unanswered /yanks or /freezes after kill returns the first outcome (R19) | kill test with 8 writers
- [ ] 83. Concurrency: parallel /yanks of one release → one 200 and the rest 409 already_yanked (or identical replays with the same key); parallel releases of equal-text-different-spelling versions → exactly one 201 | 20 parallel
- [ ] 84. Stage-1 obligations 1-121 re-hold under ecosystems with random mixed requests of all four ecosystems, repeats, restarts | oracle at full volume incl. 4 ecosystems

## Dashboard
- [ ] 85. GET /dashboard → 200 text/html, no token needed, served by the service | curl
- [ ] 86. Loads nothing from any other host: no external script, style, font, image, fetch | browser network log shows requests only to the service's origin; grep page source for `http://`/`https://`
- [ ] 87. Elements exist with the exact `data-testid`: dashboard-token (text input), dashboard-open (button), dashboard-refresh (button), dashboard-error, summary-day/-open-exposures/-overdue/-exploited-open/-risk, exposures-ecosystem (select), exposures, exposure-{dep}/{adv} (+ -package, -version, -due, -state) | locator by testid
- [ ] 88. Before dashboard-open succeeds, no `summary-*` or `exposure-*` element is visible (and no fleet data in the DOM text) | fresh page
- [ ] 89. dashboard-open with the ops token reads `GET /summary` and the first 50 exposures and shows them; the five summary fields are the plain decimal integers of GET /summary (no thousands separators, no signs, no decimals, exact for values > 2^53) (B14) | compare with API; day 2^60+7 and risk > 2^53
- [ ] 90. dashboard-error is visible with a non-empty message when the token is not the ops token (empty, unknown, team, feed, scanner token); no part of the fleet is shown with it (no `summary-*`, no `exposure-*` visible), also after a successful open when the token is replaced and open pressed again | try each token; screenshot
- [ ] 91. dashboard-error is absent or hidden after a success (and before any attempt) | locator
- [ ] 92. exposures-ecosystem is a `select` with exactly five options of values `""`, `plain`, `wren`, `heron`, `crane` | option values
- [ ] 93. Choosing an ecosystem shows the matching exposures (first 50 of `GET /exposures?ecosystem=` in that order); choosing `""` shows every ecosystem | each option against API
- [ ] 94. `exposures` children are exactly the exposure rows, at most 50, in the API order (no header/summary/"empty" child inside that container; an empty message goes elsewhere) (B14) | children count, order
- [ ] 95. Row testids `exposure-<deployment_id>/<advisory_id>` for every shown exposure; ids with `.`, `:`, `-`, `_` work | exposures with such ids
- [ ] 96. `-package` text exactly `<ecosystem> <package>` (e.g. `heron libz`, `plain libz`) | text
- [ ] 97. `-version` is the exposure's `version` text as written (e.g. `1.0.0+x`, `2:0.9~rc1-1`, `1!0.3`) | text
- [ ] 98. `-due` is `fix_by` as a plain decimal integer (exact beyond 2^53) | text
- [ ] 99. `-state` is `exploited` if exploited, else `overdue` if overdue, else `open` | one exposure of each state, one both exploited+overdue → exploited
- [ ] 100. dashboard-refresh re-reads the fleet keeping the token and the chosen ecosystem: after new requests the numbers/rows change; the filter stays | before/after a plan or scan
- [ ] 101. More than 50 exposures: only the first 50 rows; page says there are more (nice to have) | 120 exposures
- [ ] 102. No exposures (empty fleet, or filter without matches): a clear empty state, summary zeros | screenshot
- [ ] 103. Values are shown as text, not interpreted as HTML (versions with `~`, `+`, ids with `:`); error message does not echo the token | exposures with odd versions
- [ ] 104. The page works at phone width (360-390) and desktop (1280+): no overlap, clipping, sideways scrolling, unreadable text, no dead end; focus/keyboard usable (Enter in the token field opens) | screenshots under audit/screens/stage-2/
- [ ] 105. First visit: following RUN.md alone a stranger reaches the dashboard filled with a realistic example within five minutes (a seed command or script in RUN.md that loads the example, or the dashboard offers it) (B14) | RUN.md only
- [ ] 106. First screenful with the example loaded names the items to act on first (which exposures are exploited / overdue and their packages), not just counts; looks finished (title, spacing, sorting hint, state colors with text) | screenshot
- [ ] 107. Works while the API is busy (50 parallel) and slow answers show a loading state; an unreachable or failing API shows an error, not a blank page | stop the service while open
- [ ] 108. GET /dashboard needs no token but the API calls it makes do: the token is not stored in the URL, cookies or the page source served to others | view source, URL after open
- [ ] 109. The dashboard never shows a team's or other caller's data: only the ops token opens it | tokens

## Delivery
- [ ] 110. RUN.md builds and starts the stage-2 service without manual setup; image runs with `-e PORT`, `--cpus 2 --memory 3g`, no network at run time; healthy within 60 s also after restart at full volume | RUN.md by hand
- [ ] 111. All answers within 1 s at full volume with four ecosystems, 50 concurrent requests; plan with slots 1000 and 300 deployments × 30 packages; ordering of 3,000 releases of crane/heron versions (comparison cost) | timings, note only inside limit
- [ ] 112. Data volume as stage 1 (a package is eco+name; 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment) | full-size run
- [ ] 113. Stage folder: complete service from stage-1 code, stage-1 requirements still hold (R16 exact Bearer, error shapes, check order, caller table incl. new endpoints) | stage-1 edges re-run
- [ ] 114. A plan's decision quality is measured by the simulator (not by the auditor) | n/a note only
- [ ] 115. After a successful open the exposures-ecosystem select starts at `""` (all ecosystems) (tester's rule from the dispatch) | locator value after open, also after a failed then successful open
- [ ] 116. At 375 px the page does not scroll sideways (scrollWidth <= innerWidth) and the controls and summary-risk sit inside the viewport (tester's rule from the dispatch) | browser at 375 px, before and after open

## Ambiguities (readings, and the reading I will audit against unless ruled otherwise)

- **B1 Is `ecosystem` always present in responses (also `plain`), and in replays of pre-existing responses?** "Every record that names a package carries its ecosystem beside it" + examples show `heron`; no example for plain. Reading (a): always present, `"plain"` included. (b) omitted for plain. Default: (a). Replays of responses completed before a stage-1 import: "repeated exactly as it was" → the old bodies (no `ecosystem`) are returned unchanged; every response made after has it.
- **B2 Bad ecosystem values.** "Any other value is 422": `null`, `""`, a non-string, wrong case, extra whitespace → 422. Default: all 422 (null is "another value", not "absent"). For the query parameter `ecosystem`: empty/repeated → 422 (R10).
- **B3 "Same version" and uniqueness.** "every rule about a released version means the same version, not the same text": so already_released, already_yanked, unknown_release lookups of a scan entry, yank `version`, rule 3 "newer", "closes", and range "introduced older than fixed" (equal-by-order → 422). Default as stated; the stored text is the first release's text.
- **B4 Which text does an exposure/deployment show when a scan reports the same version in different text?** "as the latest scan wrote them". Default: the new text; the exposure is the same exposure (opened_day, fix_by unchanged; R12 reading: it never stopped holding).
- **B5 Does a version change of equal version close/reopen an exposure?** No (same version). Default as B4.
- **B6 Version grammars:** (a) wren: build metadata digits-only may have leading zeros or any length (only pre-release numeric ones are numbers); hyphens inside identifiers allowed (`1.0.0-a-b`); first `-` after PATCH starts the pre-release, first `+` the build; the pre-release alphanumerics compare as strings by codepoint; **numeric newer than alphanumeric** (opposite of the usual convention) — audited literally. (b) heron: release 1-5 numbers, `1` alone valid; suffix glued (`2.0rc1`, `2.0a1`) or with a dot (`.post3`, `.dev0`); `2.0.rc1` and `2.0post3` invalid; uppercase invalid. (c) crane: at most one `-`; revision any of the allowed characters (may start with a letter or `~`); digit runs ≤9 digits, leading zeros allowed in runs; epoch a number without leading zeros. Default: as written. Please confirm.
- **B7 "longer than 64 characters":** count characters of the string; a valid 64-character text is accepted; applies to all ecosystems, also in ranges and scans. Default as stated.
- **B8 advisory_id uniqueness** across ecosystems and an exposure's identity (deployment_id, advisory_id): ids global, since the exposure URL/testid use them alone. Default: global.
- **B9 Query `ecosystem` with `deployment_id`, `after`, `limit`:** filter first, then `after`, then `limit`; `has_more` over the filtered list. Default as stated. Unknown parameters ignored (R10).
- **B10 Rule 4 with slots:** a plan taking fewer than `slots` slots must have no remaining (deployment in window, not frozen, package run) pair for which a released, unyanked, newer version exists that lies outside every range of some open exposure of that deployment on that package: every such candidate costs at most one slot and fewer than `slots` means one is free. A plan that has used all `slots` slots may leave closable pairs (no rule), also zero-cost joins. Please confirm (R13 extended).
- **B11 Cost of a join:** an upgrade of `heron libz` to version X on d2 when d1 already takes X is free; to count slots, the version class is "same version", not text. Default: as stated.
- **B12 Check order for the new endpoints:** yank: token, caller (feed), body (422), key (422), repeat, stale_time, then unknown_release before already_yanked. Freeze: token, caller (team/ops), body (422 incl. from < day, until < from, Idempotency-Key), repeat, stale, then unknown/another team's deployment 404 as a state error (the deployment id is in the body, not the path). Default as stated. Please confirm 404 position for freeze (after stale_time) and that the refusal is remembered (R4).
- **B13 Freeze details:** several freezes are fine; no uniqueness; a freeze is never withdrawn; `from == day` allowed (frozen today for a plan not yet asked); team may only freeze own deployments (404 for others). A freeze does not change the highest day beyond `day`. Default as stated.
- **B14 Dashboard:**
  - (a) After a failed open the previous fleet disappears; error visible; after a later success the error hides.
  - (b) A non-ops token that is valid (team, feed, scanner) counts as "not the ops token" → error, nothing shown.
  - (c) Choosing the ecosystem before a successful open shows nothing (no fleet); after it, the change reloads rows; the summary is not filtered (GET /summary has no ecosystem).
  - (d) `exposures` has only row children; empty/loading messages sit outside it.
  - (e) Integers are shown exactly (BigInt-safe) — a client that parses JSON with `Number` breaks beyond 2^53.
  - (f) "filled with a realistic example within minutes": RUN.md must provide the way (a seed script or an in-page "load example"); a token that opens it must be stated. Default: any documented path ≤5 minutes.
  - (g) The page makes its API calls with the token in the Authorization header, never in the URL.
- **B15 "a document exported by the stage-1 service":** I read it as the accepted stage-1 folder (c7e3534). The import of a stage-1 export must also accept every kind of record that stage-1 service can export, with its HMAC check. "repeated exactly as it was": byte-equal parsed JSON bodies and status, as completed in stage 1 (no `ecosystem` key in those old bodies).
- **B16 Order of `upgrades` in a plan** (R3) is still unspecified: compared as a set (now keyed (deployment_id, ecosystem, package)). 
- **B17 Do yanks and freezes count against the data volume?** No stated limit. Default: none enforced.
- **B18 `yank` of a package/ecosystem that does not exist** is unknown_release (409), not 404. Default as stated ("A version that has not been released is 409 unknown_release").
- **B19 `window`/`day` of the freeze `from` relative to the highest day:** only `from >= day` (request day) is checked, not against the highest accepted day (a stale day is 409 by the stale rule). Default as stated.
- **B20 `GET /deployments/{id}` and `GET /exposures` ecosystem field order and presence in the `deployment.packages[]` of an empty scan** n/a.

## Sequences the rules together forbid from going wrong

- T1. heron `2.0` released; release `2.0.0` → 409 already_released; scan `2.0.0` → 200 and the deployment shows `2.0.0`; exposure `version` `2.0.0`; plan upgrade names `2.1`-style release as released text.
- T2. yank `2.0.0` of released `2.0` → answer `2.0`; yank again via `2.0` → already_yanked; plan the same day excludes it; scan of it still accepted; exposure on it stays.
- T3. only closing release yanked → plan empty though slots remain (rule 4 satisfied), a later newer unyanked release → plan uses it.
- T4. three deployments with `heron libz` exposures and slots 1: one shared version → all three upgrades in one plan; slots 1 and two needed versions → one version only, rule 4 satisfied (slots full); slots 2, plain, 3 candidates → 2.
- T5. wren `1.0.0+a` run, scan `1.0.0+b` same version: exposure unchanged (opened_day/fix_by), text updated; yank by `1.0.0+z` finds the release.
- T6. freeze d1 [12,15] created day 10: plan day 11 includes d1, 12..15 exclude, 16 includes; freeze 12..12 identical again 201; freeze `from` = day; plan for day 12 asked BEFORE the freeze was posted (day 12) stays.
- T7. team posts freeze on another team's deployment → 404 like an unknown one.
- T8. stage-1 export imported: replay of an old key returns old body without ecosystem; same key with new body 409; day boundary; already_planned for old plan days; token_taken for old held tokens; stage-1 exposures show ecosystem `plain` and keep opened_day/fix_by; scan/plan/yank/freeze continue.
- T9. crane `1.0~rc1` < `1.0` < `1.0+` ... mixed ordering used in plans: "oldest closing version" and "newer" tests on random version sets; heron epoch/suffix chains in ranges; wren numeric vs alphanumeric pre-release.
- T10. ranges with equal-by-order bounds in different spelling (`1.0` and `1.0.0` heron) → 422.
- T11. Dashboard: open with wrong token, then ops token, then wrong again; refresh after a plan; filter heron then crane then `""`; > 50 exposures; day above 2^53; ids with `.:_-`; phone width screenshots.
- T12. 50 parallel mixed requests (releases of four ecosystems, scans, yanks, freezes, plans) with kill -9 in the middle and retries by key.
- T13. Full size: 20 teams, 300 deployments x 30 packages across four ecosystems, 100 packages, 3,000 releases (heron/crane with many spellings), 600 advisories, 180 days of plans/scans/changes/yanks/freezes with model comparison of exposures (all pages, by ecosystem), summary, deployments, plans (rules 3/4 with slots), restart, export/import in the middle, dashboard at the end.
