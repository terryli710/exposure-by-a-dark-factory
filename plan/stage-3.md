# Stage 3 plan — requires, via, rule 3/4 with requirements, as_of, stage-2 import

Start: copy stage-2/ at 05f0c74 to stage-3/ (no symlinks), then change. Opened 00:12, ends 03:42. Aim: correct revision by ~02:00; up to 4 improvement attempts after.

## Work items, in order
0. Carry-over first (notes from stage 2): N1 freezes merged into intervals per deployment (plan time independent of freeze count); N2 import speed (snapshot/log-tail or bulk rebuild) if still near 10 s; N3 dashboard: Act-first links to/highlights its row with "n of N", phone order (filter + counts above Act first), layout kept while refreshing from error, age of numbers.
1. Copy stage-2 → stage-3; Dockerfile/RUN.md paths; tests run from stage-3.
2. `requires` on releases (RISKY: validation): ≤10, same ecosystem, other package, at most once, range in ecosystem order; record always shows `requires` ([] when none); idempotent equality includes it.
3. `via` on exposures (RISKY: graph edges): requirement edges among packages the deployment runs, from the release of the running version; top-level = no other running package requires it; via = top-level packages reaching it (incl. itself), package order, no repeats, [] when none (cycles). Recomputed after scans and releases? (a release record is immutable; edges depend on the version run).
4. Rule 3 third sentence (RISKY: correctness of plans): after a deployment's same-day upgrades together, every requirement of an upgraded package holds and every requirement on an upgraded package holds.
5. Rule 4 replaced (RISKY: completeness check is a search): fewer than `slots` slots only when no set of upgrades of one deployment that rule 3 allows to be added together would close an open exposure. Needs a bounded search per deployment (requirements ≤10 per release); cost in shared slots.
6. `as_of` on GET /exposures, /summary, /deployments/{id} (RISKY: history): state at end of a day — exposures open then with version/via then, exploited by exploited_day ≤ as_of, overdue as_of > fix_by; deployment criticality/windows/latest scan up to that day. 422 order after limit/after. Persistent history across restart/import/export.
7. Import of stage-2 export documents: releases require nothing, ecosystems kept, exact replay; as_of floor = highest day in the document.
8. Starting policy as amended (tester baseline; builder's policy must beat it in every quarter).
9. Speed: 1 s at full volume with requirement graphs and as_of reads; memory under 3g with history.
10. Dashboard: as_of control? (only if the spec asks — it does not; optional "day" view is extra, not required). Keep data-testids.
11. Decision quality (≤4 attempts): requirement-aware coupled upgrades, shared slots, freezes, worst quarter first.

## Risky
- Rule 4 completeness under requirements (search over sets).
- as_of history correctness and its cost (memory/time).
- via with cycles.
- Exact replay of stage-2 import bodies.
