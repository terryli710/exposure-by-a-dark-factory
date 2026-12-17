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
