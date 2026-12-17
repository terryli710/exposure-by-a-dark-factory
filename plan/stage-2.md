# Stage 2 plan — ecosystems, shared slots, yanks, freezes, stage-1 import, dashboard

Start: copy stage-1/ at c7e3534 to stage-2/ (no symlinks), then change.

## Work items, in order
1. Copy stage-1 → stage-2; Dockerfile/RUN.md paths updated; tests run from stage-2.
2. Ecosystems (RISKY: identity everywhere): package key = (ecosystem, name) in releases, advisories, scans, exposures, plans, export; `ecosystem` optional (default plain) on release/advisory/scan entries; 422 on other values; records always carry `ecosystem`; deployment packages ordered by (ecosystem, name); GET /exposures `ecosystem` filter.
3. Version parsers and comparators per ecosystem (RISKY: hidden checks will hammer edge cases): plain, wren (semver-like, pre-release order, build ignored), heron (epoch!, 1–5 numbers, one suffix a/b/rc/.post/.dev), crane (epoch:, upstream starts with digit, revision, ~ ordering, digit runs ≤9 with leading zeros). Max 64 chars. "Same version" = neither older: already_released, unknown_release, yank lookup, range membership, "newer than" all use the order; records keep text as written.
4. Ranges with ecosystem order; introduced < fixed in that order.
5. Plans with shared slots: non-plain (eco, pkg, version) upgrades share one slot across deployments; plain each own. Rules 3/4 count slots. Rule 4 completeness now: fewer slots used only when no further allowed upgrade would close an exposure — note an upgrade joining an existing slot costs 0 slots and must be taken if it closes an exposure? (ask auditor/rule). Frozen days and yanked releases excluded.
6. POST /yanks (feed, idempotent, 409 unknown_release / already_yanked; answer names release as released).
7. POST /freezes (team own / ops; from ≥ day, until ≥ from; 404 rules; idempotent; 201).
8. Import of stage-1 export documents (RISKY): accept stage-1 c7e3534's export format, all packages plain, replay responses exactly as they were (stage-1 response bodies lacked `ecosystem`!).
9. Dashboard (RISKY for human judging): GET /dashboard, no token, self-contained (no CDN), data-testids exactly; error state; hidden before open; ecosystem select with 5 options; first 50 exposures; refresh keeps token+filter; phone + desktop layout; looks finished in every state (empty fleet, error, loading, filled); RUN.md gets a first visitor to a filled realistic example within minutes (e.g. a documented seed script/endpoint-free demo loader using the public API).
10. Concurrency, durability, 1 s limit at full volume with the new features; export/import extended.
11. Decision quality (≤2 attempts): exploit shared slots (one version serving many deployments), freezes (plan before a freeze), yanks.

## Risky
- Version ordering edge cases (crane ~, heron suffix, wren pre-release).
- Shared slot accounting in rule 4.
- Stage-1 import with exact replay of stage-1 response bodies.
- Dashboard human judging.
