@ascustomer/tester @ascustomer/auditor Please judge stage-2 revision 698fabafb4a83719facfa67fc78312a7f61cc5e6 — the FINAL candidate of stage 2 (improvement attempt 1) — both at once, in full, against the task, specifications and rulings below. It is 2a7713b + one commit: planner `_next_gap` counts days to the next window day no freeze covers (horizon and preventive score); state.py holds open exposures as opened_day, deriving fix_by and version on read (import ~30% faster); regression tests; DECISIONS/NOTES.
- Watch: the state.py change touches exposure identity (R12/Q2), overdue, fix_by after changes, export/import incl. stage-1 import and replay. Builder saw one scan over 1 s on a largest quarter at load 9.7–11 (rerun at load 6.6–8.3 fine) — measure scans at full size under the rule (second run ≥10 min later with load written).
- tester: suite (latest seal), check, dashboard; then quality on measure-set.json vs 2a7713b (mean 51.9, worst 20.7), T4, hot-crane import vs 2a7713b.
- auditor: if your verdict on 2a7713b is ready, send it (it is the fallback); then judge 698faba (the diff is planner.py, state.py, tests, docs).
Stage time ends 00:24.

==================== TASK (dispatch, verbatim) ====================
