# Audit — stage 4 (read from the four specifications and rulings R1–R20, Q1–Q11, P1–P12 only; no tests, no code looked at)

Format: `- [ ] <n>. <obligation> | <how someone outside could see that it holds>`.
A line is marked `- [x] ... | <short hash>: <evidence>` only by the verdict.
`(D#)` points to an ambiguity below. All obligations of audit/stage-1.md, stage-2.md, stage-3.md continue and are re-checked with amendments, late scans, `known` and acceptances present; this file adds the new ones.
Order: amendments and withdrawals, exploits found late, exposures over time (moments, rule 5), late scans, reading what was known, accepted risk, plans (rule 4), upgrades that fail, import, starting policy, durability and size, dashboard.

## Amendments (POST /advisories/{id}/amendments)
- [ ] 1. Only the feed may amend: ops, team and scanner tokens are 403, a missing or unknown token is 401 | one call per caller
- [ ] 2. An unknown advisory id in the path is 404 not_found, before the body is looked at (invalid body on an unknown id is 404) | amend `NOPE` with `{}`
- [ ] 3. The body has `day` and at least one of `ranges`, `severity`; `{"day": 5}` alone is 422 | request
- [ ] 4. `day` must be a JSON integer ≥ 0 (string, float, bool, negative, missing → 422) | requests
- [ ] 5. `ranges`, when present, is 1 to 10 ranges, each valid as in §7 (both keys present, bounds in the advisory's ecosystem grammar, introduced older than fixed, text ≤ 64) — an empty list, 11 ranges, a bad bound, equal bounds, a bound of another ecosystem's grammar → 422 | heron advisory amended with `1.0.0.0.0.0`
- [ ] 6. `severity`, when present, is an integer 0 to 100 (101, -1, 75.0, true, "75" → 422); 0 and 100 are accepted | requests
- [ ] 7. A field not named for an amendment (`likelihood`, `ecosystem`, `package`, `advisory_id`, anything) is 422 | request
- [ ] 8. A valid amendment answers 200 `{"advisory": {...}}` with the new `ranges`/`severity` and unchanged `package`, `ecosystem`, `likelihood`, `published_day`, `exploited_day` | read the answer and GET /advisories/{id}
- [ ] 9. An amendment with only `ranges` keeps the severity; only `severity` keeps the ranges; ranges replace the old list entirely (no merge) | GET advisory
- [ ] 10. `amended_day` becomes the amendment's day (latest amendment, also when two amendments share a day, also when the values are unchanged) | GET advisory after each
- [ ] 11. An amendment takes an Idempotency-Key as §12: missing/invalid key 422, same key same body repeats the first answer (also after other amendments changed the advisory, and after a restart), same key other body or other path 409 idempotency_key_reuse | sequences
- [ ] 12. An amendment with a `day` lower than the highest accepted day is 409 stale_time, after the repeated-key check | request after a later request
- [ ] 13. Amending a withdrawn advisory is 409 withdrawn (changing nothing) | amend after withdrawal
## Withdrawals (POST /advisories/{id}/withdrawal)
- [ ] 14. Only the feed may withdraw (403/401 for others); unknown advisory 404 before the body | calls
- [ ] 15. The body is `day` only: extra field (e.g. `severity`, `ranges`) or missing/invalid `day` → 422 | requests
- [ ] 16. A withdrawal answers 200 `{"advisory": {...}}` with `withdrawn_day` = the day, other values unchanged (ranges and severity still shown as last amended) | read
- [ ] 17. Idempotency-Key as §12 (required, replay equal, reuse 409); stale_time as for every request | sequences
- [ ] 18. Withdrawing a withdrawn advisory, amending it or flagging it exploited is 409 withdrawn; GET /advisories/{id} still answers 200 | requests
- [ ] 19. From the withdrawal on the advisory "exposes nothing": its exposures are not in `GET /exposures`, not counted in `/summary` (open, overdue, exploited_open, risk), and a plan has no upgrade for them | reads after the withdrawal
- [ ] 20. A withdrawn advisory id cannot be published again (409 already_exists) | request
## The advisory record
- [ ] 21. Every advisory record (201 of POST /advisories, GET, answers of exploited/amendments/withdrawal) carries `amended_day` and `withdrawn_day`, `null` until they happen; `published_day`, `exploited_day` as before | each answer
- [ ] 22. The record's `ranges` and `severity` are the latest amended values (current, not as of any day) | GET after amendments
## Exploits found late (`since`)
- [ ] 23. `since`, when present, is a JSON integer from 0 to the flag's `day` (inclusive both ends); `since` > `day`, negative, float, bool, string, null → 422 | requests
- [ ] 24. A `since` earlier than the advisory's `published_day` is 409 before_publication; equal to `published_day` is accepted | requests at the limit
- [ ] 25. The answer shows `exploited_day` = `since` (or the flag's `day` without it); GET advisory agrees; a second flag is 409 already_exploited | requests
- [ ] 26. An exposure is `exploited` from `exploited_day` on: with `as_of` between `since` and the flag's day it already shows `exploited: true` and weight ×10 | as_of reads
- [ ] 27. With `known` before the day the flag was accepted, the same read shows the advisory as not exploited (the flag was not yet known) | known read
- [ ] 28. The flag's check order: 401, 403, 404 unknown advisory, 422 body (incl. `since`), key, repeat, stale_time, then the state errors (D6) | requests
## Exposures over time (moments)
- [ ] 29. Moments are ordered by `day`, then by the order of acceptance. What a deployment runs at a moment is what its last scan up to that moment (in that order) reported | sequences with late and same-day scans
- [ ] 30. An advisory has at a moment the ranges and severity of its last amendment up to that moment, else those it was published with | amendment sequences
- [ ] 31. An advisory covers nothing before its publication moment and nothing after its withdrawal moment | as_of before publication/after withdrawal; late scan older than publication
- [ ] 32. An exposure runs from the moment rule 2 starts to hold to the moment it stops; its `opened_day` is the day of its first moment | all the sequences below
- [ ] 33. A late scan that pulls the start of a vulnerable run to an earlier day sets `opened_day` to that earlier day; a late scan that is safe in the middle of a vulnerable run splits it: the part after it is a new exposure with `opened_day` of the later scan | sequences S1, S2
- [ ] 34. Two states that hold in succession with a stop between them, also within one day (scan safe, then scan vulnerable, both of day d in that acceptance order), are two exposures, the second with `opened_day` d (R12 continues) | sequence S16
- [ ] 35. A scan or amendment that keeps the exposure holding (same package, version still inside some range) keeps it: same `opened_day`; `version` text and `via` are those at the day read (R12, Q2, P11) | sequences
- [ ] 36. An advisory published after a deployment began running the version: the exposure starts at the publication moment (`opened_day` = `published_day`), also when a late scan older than the publication reports the version | sequence S3
- [ ] 37. Rule 5: `fix_by` = `opened_day` + days for the advisory's severity on the day read (§9 table), the day read being the highest accepted `day` or `as_of`; so an amendment of severity moves `fix_by` of exposures already open, and `as_of` before the amendment shows the old `fix_by` | S5
- [ ] 38. `overdue` is whether the day read > `fix_by` (and not accepted, obligation 78); `exploited` whether `exploited_day` ≤ day read | S5
- [ ] 39. Weight on day d uses the criticality, the severity and the `exploited_day` as they stand on day d, ×5 when d > `fix_by` as computed for day d | summary risk vs hand sum
- [ ] 40. `GET /exposures` without `as_of` shows exactly the exposures that hold now (after every accepted request in moment order); a late scan older than the deployment's last scan changes nothing now | S4
- [ ] 41. With `as_of` d the exposures are those open at the end of day d, after every accepted request with `day` ≤ d, including late scans accepted afterwards | S1
- [ ] 42. `GET /summary` and `GET /exposures` agree for every day read: counts and `risk` of the summary are those of the exposure list (weights of the day), with and without `as_of`/`known` | compare on random days
## Late scans
- [ ] 43. A scan whose `day` is at most 14 lower than the highest accepted `day` is accepted (200); 15 lower is 409 stale_time (exact boundary, also when the highest day is below 15: every day ≥ 0 accepted) | requests at 14/15
- [ ] 44. The highest accepted day does not move down or up with a late scan; later requests (not scans) of a day lower than the highest are still 409 stale_time: release, advisory, amendment, withdrawal, flag, yank, freeze, change, token, plan, acceptance, also at 1 lower | one request of each kind
- [ ] 45. A repeat of an earlier request with the same key and body still answers with its first response, also when its `day` is now stale (R4, §12), before the stale_time check | replay after the highest day rose
- [ ] 46. A scan lower than another scan of the same deployment changes what that deployment runs only until the later scan: read now, the deployment runs the later scan's list | GET deployment
- [ ] 47. A late scan with no later scan on that deployment is what the deployment runs now | GET deployment of a deployment last scanned earlier
- [ ] 48. `last_scan_day` is the highest `day` among the deployment's scans (a late scan does not lower it; a scan of the same highest day leaves it) | GET deployment
- [ ] 49. `GET /deployments/{id}?as_of=d` shows the latest scan up to d (highest scan day ≤ d, ties by acceptance order) with its packages and its `day` as `last_scan_day` (`null` without one); a late scan accepted afterwards is included when its day ≤ d | reads
- [ ] 50. A scan of an unreleased package/version is 409 unknown_release after stale_time; a scan more than 14 lower with an unknown release is stale_time (D12) | requests
- [ ] 51. An unchanged list in a scan is accepted and still counts (`last_scan_day`, moments) | S4
- [ ] 52. Late scans keep the other §8 rules: duplicate package 422, empty list means runs nothing, ecosystem entries | requests
## Reading what was known (`known`)
- [ ] 53. `known` is accepted on `GET /exposures` and `GET /summary` together with `as_of`: a decimal integer from `as_of` to the highest accepted day, inclusive both ends | known = as_of, known = highest
- [ ] 54. `known` below `as_of`, above the highest day, non-decimal, empty, repeated, or without `as_of` is 422 validation_failed; the `as_of` errors come first (invalid `as_of` with any `known` is that 422) and `limit`/`after` before both | requests
- [ ] 55. With `known` k, the answer for day `as_of` is the one of a service that had accepted only the requests accepted before it first accepted a request with `day` > k: later-accepted late scans, amendments, withdrawals, flags, acceptances, releases, changes, freezes, yanks of day ≤ as_of are left out | S9
- [ ] 56. A late scan with `day` ≤ k accepted after a request with `day` > k is left out of the `known=k` answer and is in the `known=j` answer for j ≥ that later day, and in the plain `as_of` answer | S9
- [ ] 57. `known` = highest accepted day gives the same answer as the same read without `known` | compare
- [ ] 58. Refused requests (4xx), repeats of earlier requests and `/_test` calls do not make a cutoff; only accepted 200/201 requests do, and a late scan (day ≤ highest) with `day` > k does | S9
- [ ] 59. The summary with `known` has `day` = `as_of` and counts/risk worked out from the exposures shown, with accepted risk (78–80) as known then | summary known
- [ ] 60. `exploited`, `overdue`, `fix_by`, `accepted_until`, `version`, `via`, `requires` under `known` are those of the knowledge set at day `as_of` | reads
- [ ] 61. Pagination (`limit`, `after`, `has_more`, `ecosystem`, `deployment_id`) behaves unchanged with `as_of` and `known` | pages through
- [ ] 62. A team may use `as_of` and `known` on its own deployments' exposures only; `/summary` stays 403 for a team (P5) | calls
- [ ] 63. `known` on `GET /deployments/{id}` is not part of the contract: ignored like any unknown parameter (R10, D14) | note only
## Accepted risk (POST /acceptances)
- [ ] 64. Team (own deployments) and ops may post an acceptance; feed and scanner are 403; no token 401 | calls
- [ ] 65. Body: `deployment_id`, `advisory_id`, `until`, `day`, all required, nothing else (extra field, missing field, wrong type → 422); `until` and `day` are JSON integers ≥ 0 | requests
- [ ] 66. `until` < `day` is 422; `until` = `day` is accepted (covers the one day) | requests at the limit
- [ ] 67. Answer 201 `{"acceptance": {"deployment_id", "advisory_id", "from": <the request's day>, "until"}}` (no `day` key) | read the answer
- [ ] 68. An unknown deployment, or another team's deployment to a team, is 404 not_found (state step, remembered under R4); an unknown advisory, a withdrawn advisory, and an advisory to which the deployment has no open exposure (closed, never exposed, other package/ecosystem) is 409 not_exposed | requests; for a team the answer for another team's deployment is 404, never 409
- [ ] 69. Check order: token, caller, body 422 (incl. `until` < `day`), Idempotency-Key 422, repeated key, stale_time, 404 deployment, 409 not_exposed | one request per step
- [ ] 70. Idempotency-Key required (1–200 chars, else 422), same key same body repeats the first answer (also a remembered 404/409, after a restart, after the exposure closed or opened), reuse with another body or path 409 idempotency_key_reuse | sequences
- [ ] 71. A new acceptance of an already accepted exposure is allowed (201) and may extend or shorten what applies; acceptances accumulate (none replaces another) | two acceptances
- [ ] 72. An exposure is accepted on day x when some acceptance of its deployment and advisory has `from` ≤ x ≤ `until`; the day read is the highest accepted day, or `as_of` | reads on and around `from` and `until`
- [ ] 73. Every exposure record carries `accepted_until`: the highest `until` among the acceptances that cover the day read, else `null` (also in team reads and under `as_of`/`known`) | reads
- [ ] 74. On a day it is accepted an exposure is not `overdue` (even when x > `fix_by`) and its weight is 0; the day after the last covering `until` it is overdue again with ×5 when x > `fix_by` | reads on until and until+1
- [ ] 75. An accepted exposure is still open: it stays in `GET /exposures`, in `open_exposures` and, when exploited, in `exploited_open`; only `overdue` and `risk` exclude it | summary vs list
- [ ] 76. An acceptance starts at `day` (the request's): `as_of` before `from` shows the exposure not accepted (`accepted_until` null, weight and overdue as without it) | as_of before `from`
- [ ] 77. Acceptance attaches to the pair (deployment, advisory): if the exposure closes and a later one opens inside [from, until], that one is accepted too (D9) | S10
- [ ] 78. `accepted_until` and acceptance effects are part of the knowledge set: `known` before the acceptance was accepted shows none | S9 variant
## Plans (rules 3, 4) and accepted risk
- [ ] 79. Rule 4: a plan with fewer than `slots` slots must still close any exposure, by a set of upgrades of one deployment that rule 3 allows, except that exposures accepted on the plan's day are not counted: a set that would close only accepted exposures is not owed; a set that closes an accepted and a non-accepted exposure is owed | S12
- [ ] 80. The plan's day is ≥ the highest day: acceptance is judged on the plan's day (from ≤ day ≤ until); an acceptance that ended the day before does not excuse | S12
- [ ] 81. Plans use the amended `ranges` (an upgrade closes an exposure when the current ranges do not contain the version), the current exposures only (withdrawn advisories give none), late-scan state as the deployment runs it now | S6
- [ ] 82. Rules 1–4 of stages 1–3 continue (requirements, slots, yanks, freezes, windows, one plan per day, 409 already_planned) | stage-3 obligations on this build
## Upgrades that fail
- [ ] 83. A plan changes nothing a deployment runs; a deployment whose team did not carry out an upgrade keeps running what it ran, and the next scan of it may be unchanged (accepted, same exposure, same `opened_day`) | S13
- [ ] 84. A later plan may propose the same upgrade again (one plan per day; "at most one per deployment and package" is per plan) | S13
## Upgrades (import)
- [ ] 85. `POST /_test/import` accepts a stage-3 export (from the accepted stage-3 folder c609a23): 204; advisories read with `amended_day` null and `withdrawn_day` null, no acceptances (`accepted_until` null), the highest accepted day is the document's | import, reads
- [ ] 86. A response completed before the stage-3 export is repeated exactly as it was (old advisory bodies without `amended_day`/`withdrawn_day`, old scan bodies) | replay old keys
- [ ] 87. After a stage-3 import a scan with `day` below the highest day the document records is 409 stale_time (the 14-day window starts only above it; one day below, 409), and a scan at the highest day or above is accepted; later the window of 14 below the then-highest day applies | scans at H-1, H, then after a scan at H+20 a scan at H+10 and H+5
- [ ] 88. After such an import `known` below that highest day is 422 (also with `as_of` ≥ floor on the stage-2 rule); `known` ≥ it is valid | requests
- [ ] 89. The `as_of` floor of stage 3 (stage-2 import: below the document's highest day is 422) continues; stage-1 and stage-2 exports are still accepted (D10); foreign or altered documents 422 changing nothing (R20) | imports
- [ ] 90. Export of this service, then import (also into a fresh container after reset): every read, including `as_of`/`known` reads, replays of keys and later behaviour equal those of the service before — which needs the order of acceptance | S15
- [ ] 91. A reset removes amendments, withdrawals, acceptances, late scans, the floors and the acceptance order | reset then reads
## Durability and size
- [ ] 92. Everything above survives SIGKILL after the answer was sent (amendments, withdrawals, flags with `since`, acceptances, late scans and the order that `known` needs) and a retry of a request killed before its answer returns the answer the service produced (R19) | kill sequences S14
- [ ] 93. Every request answers within 1 s at the full volume (20 teams, 300 deployments, 100 packages, 3000 releases, 600 advisories, 30 packages per deployment, 180 days) with late scans, amendments, acceptances present: `as_of` and `known` reads at the lowest day, export (R15), import 10 s, plans, scans | full-size run
- [ ] 94. No 5xx anywhere (fuzz on the new endpoints and parameters) | fuzz
## Dashboard (stage-2 obligations continue; stage 4 states nothing new)
- [ ] 95. The dashboard keeps all stage-2 and stage-3 obligations (test ids, ops token, 50 rows, `-due` = `fix_by`, `-state` exploited/overdue/open) with amended and accepted data; an accepted exposure shows `open` or `exploited` (never `overdue`) | example with acceptance and amendment
- [ ] 96. RUN.md still starts the service and fills the screen with a realistic example within five minutes, now including an example that exercises stage-4 data (amendment, acceptance) if the page shows it | RUN.md alone
- [ ] 97. The carried items of stage 3 are reported with a measurement: KL1 (planted csp4 instances), trap_cyc plan 0.70 s and scan behind it, export R15 0.94 s at crane maximum history, import 4.6–5.9 s, dashboard (rows beyond 50, phone Act first collapsed to 3, age ticking and old figures greyed, stray "·") | measurements
- [ ] 98. After a stage-3 import, `as_of` on every day below the document's highest day H is valid (no stage-4 floor on `as_of`; P6) and equals the stage-3 service's answer for that day, with the new fields (`accepted_until`, `amended_day`, `withdrawn_day`) null | "the quarter continues from where the export left it", "shows each day as it is known now", P6; compare `as_of` 0..H with the stage-3 build's answers on the same export (tester's item a)
- [ ] 99. After a stage-3 import a scan dated below H is 409 stale_time even when the highest accepted day has since risen (H-1 is 409 when the highest is H+5); the 14-day window never reaches below H | "a scan dated before the highest `day` the document records is 409 stale_time" (tester's item b)
- [ ] 100. An export taken from a service that imported a stage-3 document carries both floors (scan floor H and `known` floor H); after reset and import of that export they still hold | §13 "After an import, the service behaves as the exporting one would have" (tester's item c)

## Sequences the rules together forbid from going wrong
- S1. Late scan splits a run: deployment d1 scanned day 3 vulnerable `1.0.0`, then day 10 vulnerable `1.0.0`; then a late scan day 6 safe `1.2.0`, accepted after the day-10 scan (highest 10). Now: one exposure, `opened_day` 10, `last_scan_day` 10, the day-10 scan's packages. as_of 5: `opened_day` 3. as_of 7: none. as_of 10: `opened_day` 10. With `known` 7 (the late scan was accepted after a request of day 10 > 7, so it is left out) as_of 7 shows the exposure `opened_day` 3; `known` 10 as_of 7 shows none.
- S2. Late scan pulls the start earlier: only a day-10 scan vulnerable; then late scan day 6 vulnerable: `opened_day` 6, `fix_by` 6 + days; as_of 8 shows it; as_of 5 none; fix_by overdue now computed from 6.
- S3. Late scan older than the advisory: advisory published day 8; scans day 12 vulnerable and then a late scan day 2 vulnerable (accepted after, highest 12): exposure from the publication moment, `opened_day` 8.
- S4. Late scan older than the deployment's last scan: current reads, `last_scan_day` and `/summary` unchanged; a scan of the same day twice: the second accepted wins.
- S5. Amendment moves `fix_by`: advisory severity 95 (+7), exposure opened day 3 (`fix_by` 10); on day 8 amended to severity 20 (+180): now `fix_by` 183, `overdue` false at day 11 where it was overdue before; as_of 9 (before the amendment? day 8 amendment ≤ 9: new) vs as_of 7: `fix_by` 10; the summary `risk` uses the severity of the day read; amending back to 95 on day 12: `fix_by` 10 again, `overdue` true, weight ×5.
- S6. Amendment ranges close the exposure ("fixed" below the run version) then amendment re-covers it: the second is a new exposure with `opened_day` of the re-covering amendment; a plan between them has no upgrade for it.
- S7. Withdrawal: as_of the day before shows the exposures with the then values; as_of the day itself none; `known` before the withdrawal was accepted shows them again; GET advisory shows the withdrawn day.
- S8. Flag with `since`: exposures open since day 3; flag on day 20 with since 9: as_of 10 `exploited` true with weight ×10; as_of 8 false; known 19 as_of 10 false; `exploited_day` 9.
- S9. Knowledge set: requests accepted: A (day 5), B (day 9 request, raising highest to 9), late scan C (day 6). known 5: shows neither B nor C; known 6 (no request with day > 6 before B...) shows C? C was accepted after B (day 9 > 6), so known 6 excludes C; known 9 includes B and C; as_of 6 known 9 shows C; as_of 6 with no known shows C.
- S10. Acceptance: exposure open day 12; accepted from 12 until 40; at day 41 overdue and ×5 again; second acceptance until 60 on day 30: `accepted_until` 60 on days 30–40... the highest `until` among those covering the day read; as_of 11 not accepted.
- S11. Acceptance refusals: exposure closed by a scan → 409 not_exposed; unknown advisory 409; other team's deployment 404; the same refusal repeated after the exposure re-opened returns the first answer (key), a new key now 201.
- S12. Rule 4 with accepted: deployment with one closable exposure, accepted on the plan day, slots 5: an empty plan is allowed (and an upgrade is allowed too); the day after `until` the same plan must close it; two exposures on one package, only one accepted: must close.
- S13. Failed upgrade: plan on day 7 upgrades `libz` on d1; the scan of day 8 is unchanged (accepted, exposure still open, same `opened_day`); plan on day 8 proposes the upgrade again.
- S14. Kill after each of amendment, withdrawal, flag with since, acceptance, late scan; retry with the same key returns the original answer; `known` reads equal before and after.
- S15. Export, reset, import of a service that has late scans, amendments, acceptances: `known` reads for every pair (as_of, known) equal; a key replay equal; a second export equal.
- S16. Same-day order: two scans on day d (safe, then vulnerable) after a vulnerable run: new exposure `opened_day` d; two amendments on day d: the last wins; the same on both sides of a restart.
- S17. Limits: `since` = 0, = `day`, = `published_day`; `until` = `day`; `known` = `as_of`, = highest; scan at highest − 14, highest − 15; highest < 14; days beyond 2^53.
- S18. Two things at once: amendment and late scan on the same day; acceptance and amendment of severity; withdrawal and a retry of an earlier acceptance.
- S19. Stage-3 import: scan at H−1 409, H 200; `known` H−1 422, H 200; a replay of an old advisory publication equal to the old body; GET of that advisory carries `amended_day`/`withdrawn_day`.
- S20. Team reads: team A's `accepted_until` visible to A; team B gets 404 for A's deployment acceptances; team reads with `known`.

## Ambiguities (reading A / reading B; what I check by default)
- D1 "A scan with a lower `day` than another scan of the same deployment changes what that deployment runs only until the later scan." The later scan is the one with the higher day; for equal days the later accepted (the moment rule). Alternative: the later accepted scan. By default A (by day, ties by acceptance).
- D2 "the days §9 gives for the advisory's severity on the day read": A) the severity after every amendment of day ≤ the day read (end of day, in the knowledge set); B) severity at the exposure's opening day (stage-1 behaviour). A follows "restated by moment" and "never changes" being dropped; I check A.
- D3 Exposure identity: A) continuous run in moment order, with intermediate same-day moments counted (a stop and a restart on one day make two exposures, `opened_day` equal to the second's day); B) day-end states only (merge). A (R12 already says same day across two scans is new). Same for amendments and a withdrawal-free sequence.
- D4 `known` cutoff: "accepted before it first accepted a request with a `day` greater than `known`": only 200/201 requests count (not refusals, not replays, not `/_test`); the cutoff request itself is outside; does a `/_test/import` count as before everything? Default: the document's requests are all before.
- D5 Floors after a stage-3 import: scan below H is 409; `known` below H is 422; `as_of` below H is not stated (stage-3 import carries its own history; as_of ≥ 0 ok). Default: as_of floor only for stage-2/stage-1 documents (P6).
- D6 Order of refusals on a flag: `withdrawn`, `already_exploited`, `before_publication` are all state errors. Readings: (a) withdrawn first (the sentence names flagging a withdrawn advisory), then before_publication, then already_exploited; (b) document order. I accept either for combinations and test only single conditions. Same question for amend/withdraw: withdrawn is the only state error.
- D7 Acceptance `not_exposed` for a withdrawn advisory: A) 409 not_exposed (the sentence about withdrawn names amend/withdraw/flag only; no exposure); B) 409 withdrawn. Default A.
- D8 "open exposure" for not_exposed is "now" or "on `day`": the same, because `day` ≥ highest and nothing is accepted in between (only a late scan could differ and acceptances are not late). Check at `day` > highest.
- D9 Acceptance attaches to the pair (A) or to the exposure that existed at request time (B). Text: "an acceptance of its deployment and advisory" — A.
- D10 Stage-1 and stage-2 exports: still accepted ("also" is cumulative); the floors for scans/known after them are not stated: assume the same floor as stage-3 (careful reader), not a rejection ground.
- D11 Late scan and releases of a later day: a scan on day 5 reporting a release published with day 8 (accepted before): A) accepted (the release exists), B) 409 unknown_release (not yet released on day 5). Stage-3 P12 says requirements come from releases with day ≤ `as_of`, so under A the as_of 6 read shows the deployment running a release that does not exist yet then. Ask lead for a ruling; I default to A and do not mark a difference.
- D12 Order between `stale_time` (more than 14 lower) and `unknown_release` for a late scan: stale_time first (§4 order). Check order of a scan: 422 body, key, repeat, stale_time, 404 deployment? Stage-1: path id before the body (404 unknown deployment first); no change.
- D13 `accepted_until` when an acceptance covers the day but the exposure is closed: not shown (no exposure). When two covered: the highest `until` (also if the first extends beyond).
- D14 `known` on `GET /deployments/{id}`: not named; ignored (R10).
- D15 Dashboard: the spec asks nothing for stage 4 (no mention of `accepted_until`, acceptances or amendments). State shown for an accepted exposure follows `overdue`/`exploited`; improvement only: show "accepted until n" and drop accepted ones from Act first. Not an obligation.
- D16 "The highest accepted `day`" after a stage-3 import with a stage-3 floor carried over (P6): H is the document's; scan floor H.
- D17 Rule 4 "Rule 4 does not count an exposure accepted on the plan's day": whether upgrading an accepted exposure is allowed: yes (rule 3 allows it); only the obligation is dropped. Starting policy leaves them off the list.
- D18 Amendment `ranges` empty list vs §7 "ranges holds 1 to 10 ranges": 422.
- D19 `since` when the advisory's `exploited_day` would be later than an existing acceptance etc.: no interaction.
- D20 Weights of the quarter's loss use the severity of the day (amended); the starting policy ranks by weight on that day (stage-3 policy), accepted ones left off.
