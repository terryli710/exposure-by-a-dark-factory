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
