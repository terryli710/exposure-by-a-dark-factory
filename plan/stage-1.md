# Stage 1 plan — Exposure service, API + planning

## Work items, in order
1. Skeleton: Dockerfile, RUN.md, HTTP server on $PORT, GET /health, error envelope, auth (bearer → caller), check order (§4: token, permission, path ids, body, repeated key, stale_time, state).
2. Durable storage (RISKY): every 2xx/4xx response that a client saw must survive `kill -9`. Simplest correct: single writer, append-only log or SQLite with synchronous commit before response; idempotency records persisted in the same transaction as the state change.
3. Strict validation (RISKY for hidden checks): unknown fields → 422 at every object level; versions regex `^(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2}$`; ids/package regex; ints not bools/floats; ranges introduced<fixed; windows distinct 0..6; slots 0..1000; limit 1..500; after format.
4. Reset/teams/tokens: /_test/reset (204, atomic, 422 changes nothing), POST /tokens (exactly one of role/feed/scanner + team_id — see rulings), token_taken across all ever-held tokens; idempotency keys scoped to caller not token.
5. Releases, advisories, exploited flag, GET advisory.
6. Scans, deployment record, changes (effective from change day; criticality history needed for weights per day).
7. Exposures (RISKY): open/close events on scan and on advisory publication; fix_by fixed at open; new exposure after reopen; listing order, pagination, team scoping, overdue vs highest accepted day.
8. Idempotency (RISKY): replay identical status+body incl. refusals, before stale_time; reuse with different body/path → 409; survive restart.
9. Summary: risk with criticality on day d, exploited ≤ d, overdue d > fix_by.
10. Plans: rules 3 & 4 — must fill all slots while any upgrade could close an open exposure; one per day; 409 already_planned.
11. Export/import: full state incl. idempotency records; reject foreign docs (signature/format marker + validation) with 422 changing nothing.
12. Concurrency: 50 in-flight; serialise state changes (one lock) so stale_time/idempotency are consistent; each request < 1 s at full data volume (300 deployments × 30 pkgs, 600 advisories, 3000 releases).
13. Decision quality (after correct revision, ≤2 attempts): plan better than §14 policy on loss — e.g. prefer upgrades closing multiple exposures on one (deployment, package) (choose version closing most weight), account for exploited/overdue multipliers, windows (deployments with rare windows first), upcoming fix_by deadlines.

## Risky
- Durability under kill -9 with fast responses (fsync cost vs 1 s limit).
- Rule 4 completeness vs. "one per deployment and package" with version choice.
- Exposure lifecycle when publication and scans interleave; reopen semantics.
- Idempotency + stale_time ordering + restart.
- Strict 422 on unknown fields everywhere.
