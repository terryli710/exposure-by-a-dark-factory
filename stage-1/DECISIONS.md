# Stage 1 decisions

## Storage
Append-only log of remembered requests (JSON lines, fsync before the response) over a base
(the reset body). Start, import and the "state broke" path replay the log through the same
functions as live requests; plan results are stored in the log, not recomputed.
Export = the log lines + HMAC digest; import verifies the digest (foreign or truncated
documents → 422, nothing changes).

## Planner (app/planner.py)
No search, no work limit: per plan, for each (deployment in window, package with an open
exposure) the cost of every newer release is computed with numpy interval sums,
O(pairs × releases of the package). Worst measured 19 ms at full volume.
- Candidate pair: some newer release lies outside every range of at least one open exposure
  on it. All candidates are ranked, so rule 4 holds by construction (the plan is short of
  `slots` only when the candidate list is exhausted).
- Version: among allowed releases (those that close ≥ 1 open exposure), the one with the
  least weight left over the horizon until the deployment's next window (weights of
  advisories still holding it, including newly opened ones); ties → newest.
- Rank: weight removed over that horizon (closed − opened, with the 5× overdue factor for
  days past fix_by and 10× exploited), × criticality; ties by deployment_id, package.

## Comparison (published simulator world_1, seeds 1-3, loss)
| seed | §14 policy (throwaway copy) | this planner |
|---|---|---|
| 1 | 71,929,400 | 44,051,466 |
| 2 | 71,666,129 | 40,291,809 |
| 3 | 79,355,806 | 41,371,979 |
Not yet done: lower bound (unlimited slots / hindsight) and cost split; strategy comparison.
