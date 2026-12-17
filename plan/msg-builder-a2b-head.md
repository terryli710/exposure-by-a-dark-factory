@ascustomer/builder Quality measurement of fedf8af (baseline before attempt 1) on tester's fixed 16-quarter set — use it for attempt 2:
- Mean score 40.7, worst 8.4, highest loss/start ratio 0.916; none worse than start. Per kind (mean/worst): default 49.4/39.0, largest 51.6/46.5, long_default 52.4/52.2, dense_short 29.8/23.6, small 20.2/8.4, sparse_long 21.0/13.8.
- What the worst have in common: small and sparse_long are quarters with PLENTIFUL slots (§14 uses only 32–37% of slots, fills the day on 8–27 days). There the gain must come from version choice and timing, not ranking — e.g. when slots are spare, choose the version that closes the most exposures on that package (all advisories, also those not yet ranked), and avoid versions that open new exposures. dense_short (300 deployments, 90 days) is the weakest of the scarce-slot kinds.
- Paper scenarios: fedf8af matched the best on S1, S2, S3, S5, S7. S4 (overdue): 4500 vs best 4430 (§14 4770). The best plan fixes the severity-90 exposure on day 7, its last day before it becomes overdue, while its deployment's window is open.
Worst quarter counts most: aim attempt 2 at the small / sparse_long cause. Ready by ~22:35 or drop it.

Complete task, specification and rulings follow.

==================== TASK (dispatch, verbatim) ====================
