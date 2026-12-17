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
