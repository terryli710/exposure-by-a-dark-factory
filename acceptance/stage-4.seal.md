# Stage 4 acceptance suite — seal

The seal was computed before any stage-4 product code was seen (no stage-4 offer exists; `test/world_4.py` and `held.py` have not been opened).

- Suite: `tester/stage-4/` (run: `tester/stage-4/run.sh <stage-folder>`). It covers stages 1–3 and adds the stage-4 files.
- Digest: `cd stage-4 && find . -type f -not -path "*/__pycache__/*" -not -path "*/.claude/*" | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256`
  = `f15f93a3995cc00ec1f641e927a44e3094b1eed48f08690873662f8a5cb6942c`
- Tests: 871 (pytest items, parametrised cases counted one by one). Of these, 10 are dashboard tests run in Chromium.
- Inputs: the specification (all four files), the auditor's reading `audit/stage-4.md` at 9e19312, and the rulings S1–S14 in `plan/rulings-4.md` (up to 7c120ee).
- Fixtures for stage-3 imports: `fixtures/s3_small.json` and `fixtures/s3_random.json`. Both were exported by the accepted stage-3 image (c609a23) with `fixtures/gen_s3_fixtures.py`.

## Obligations of audit/stage-4.md → tests

Abbreviations: A = test_amend, S = test_since, L = test_late, K = test_known, C = test_accept, R4 = test_random4, X4 = test_restart4, P4 = test_concurrency4, U4 = test_upgrade4, Z4 = test_scale4, F4 = test_fuzz4, D = test_dashboard.

| # | tests |
|---|---|
| 1 | A::test_only_feed |
| 2 | A::test_unknown_advisory_404_before_body |
| 3 | A::test_bad_amendment_is_422 |
| 4 | A::test_bad_amendment_is_422 |
| 5 | A::test_bad_amendment_is_422, A::test_amendment_bounds_of_another_ecosystem_grammar_is_422 |
| 6 | A::test_bad_amendment_is_422 (0 and 100 in A::test_amendment_answer_and_record) |
| 7 | A::test_bad_amendment_is_422 |
| 8 | A::test_amendment_answer_and_record |
| 9 | A::test_amendment_answer_and_record, R4::test_random_history_all_reads (advisory records) |
| 10 | A::test_amendment_answer_and_record |
| 11 | A::test_key_required, A::test_idempotency_amend_withdraw, P4::test_same_key_parallel_stage4 |
| 12 | A::test_amend_and_withdraw_stale_time, L::test_every_other_request_keeps_stale_time |
| 13 | A::test_withdrawn_refusals |
| 14 | A::test_only_feed, A::test_unknown_advisory_404_before_body |
| 15 | A::test_bad_withdrawal_is_422 |
| 16 | A::test_withdrawal_answer_and_record |
| 17 | A::test_key_required, A::test_idempotency_amend_withdraw, A::test_amend_and_withdraw_stale_time |
| 18 | A::test_withdrawn_refusals, P4::test_parallel_withdraw_and_flag |
| 19 | A::test_withdrawal_exposes_nothing, R4::test_random_history_all_reads |
| 20 | A::test_withdrawn_refusals |
| 21 | A::test_record_shape_new_and_flagged, R4 (advisory records), U4::test_import_stage3_export_reads_and_replays |
| 22 | A::test_amendment_answer_and_record, R4::test_random_history_all_reads |
| 23 | S::test_bad_since_is_422, S::test_since_limits |
| 24 | S::test_since_limits |
| 25 | S::test_since_limits, S::test_without_since_is_the_flag_day, S::test_since_zero_on_day_zero_advisory |
| 26 | S::test_since_shows_exploited_now_and_weight, S::test_known_before_the_flag_shows_not_exploited (ruling S14) |
| 27 | S::test_known_before_the_flag_shows_not_exploited |
| 28 | S::test_flag_check_order |
| 29 | L::test_late_scan_only_until_the_later_scan, L::test_same_day_two_scans_make_two_runs, R4 |
| 30 | A::test_amended_ranges_close_and_reopen, L::test_late_scan_before_an_amendment_uses_old_ranges |
| 31 | A::test_withdrawal_exposes_nothing, L::test_pull_start_to_before_the_advisory |
| 32 | L::test_split_a_run, L::test_pull_the_start_earlier, R4 |
| 33 | L::test_split_a_run, L::test_pull_the_start_earlier |
| 34 | L::test_same_day_two_scans_make_two_runs, A::test_amended_ranges_close_and_reopen |
| 35 | A::test_amended_ranges_close_and_reopen, R4 (oracle on every read) |
| 36 | L::test_pull_start_to_before_the_advisory |
| 37 | A::test_amended_severity_moves_fix_by, C::test_acceptance_and_severity_amendment |
| 38 | A::test_amended_severity_moves_fix_by, S::test_since_shows_exploited_now_and_weight |
| 39 | A::test_amended_severity_moves_fix_by, S::test_since_shows_exploited_now_and_weight, R4 (summaries) |
| 40 | L::test_late_scan_does_not_change_summary_now, L::test_late_scan_only_until_the_later_scan |
| 41 | L::test_split_a_run, L::test_pull_the_start_earlier, R4 |
| 42 | R4 (summary and exposures for every (as_of, known)), Z4 |
| 43 | L::test_window_14_and_15, L::test_window_when_highest_below_15 |
| 44 | L::test_every_other_request_keeps_stale_time |
| 45 | L::test_repeat_of_a_late_scan_before_stale, A::test_idempotency_amend_withdraw, C::test_idempotent |
| 46 | L::test_late_scan_only_until_the_later_scan |
| 47 | L::test_late_scan_without_later_scan_is_what_runs_now |
| 48 | L::test_late_scan_keeps_section_8, L::test_late_scan_only_until_the_later_scan |
| 49 | R4 (deployments as_of on every day), L |
| 50 | L::test_stale_scan_order |
| 51 | L::test_late_scan_keeps_section_8 |
| 52 | L::test_late_scan_keeps_section_8, L::test_stale_scan_order (duplicate 422) |
| 53 | K::test_known_limits_and_order |
| 54 | K::test_bad_known_is_422, K::test_repeated_known_is_422, K::test_known_limits_and_order |
| 55 | K::test_knowledge_set_by_hand, K::test_known_mixed_history, R4 |
| 56 | K::test_knowledge_set_by_hand, P4::test_parallel_late_scans_and_acceptances |
| 57 | K::test_known_limits_and_order, R4 (both reads against one oracle) |
| 58 | K::test_refusals_and_repeats_do_not_cut |
| 59 | K::test_known_mixed_history, R4 |
| 60 | K::test_known_mixed_history, C::test_accepted_until_overdue_and_weight, S::test_known_before_the_flag_shows_not_exploited |
| 61 | K::test_known_pages |
| 62 | K::test_known_callers |
| 63 | no test: not required (ruling S11, note only) |
| 64 | C::test_callers |
| 65 | C::test_bad_body_is_422 |
| 66 | C::test_bad_body_is_422, C::test_answer_and_until_equal_day |
| 67 | C::test_answer_and_until_equal_day |
| 68 | C::test_refusals_and_order |
| 69 | C::test_refusals_and_order |
| 70 | C::test_key_required, C::test_idempotent, X4::test_kill_keeps_stage4_writes, P4::test_same_key_parallel_stage4 |
| 71 | C::test_accepted_until_overdue_and_weight, P4::test_parallel_late_scans_and_acceptances |
| 72 | C::test_accepted_until_overdue_and_weight |
| 73 | C::test_accepted_until_overdue_and_weight (team and known reads), R4 |
| 74 | C::test_accepted_until_overdue_and_weight |
| 75 | C::test_accepted_until_overdue_and_weight |
| 76 | C::test_accepted_until_overdue_and_weight |
| 77 | C::test_acceptance_attaches_to_the_pair |
| 78 | C::test_accepted_until_overdue_and_weight, R4 |
| 79 | C::test_rule4_skips_only_accepted_on_the_plan_day, C::test_rule4_closes_the_unaccepted_exposure |
| 80 | C::test_rule4_skips_only_accepted_on_the_plan_day |
| 81 | A::test_plan_uses_amended_ranges, L::test_plan_uses_what_runs_now |
| 82 | test_plans2, test_requires, test_yank_freeze, test_scale3 (carried) |
| 83 | C::test_failed_upgrade_and_repeat |
| 84 | C::test_failed_upgrade_and_repeat |
| 85 | U4::test_import_stage3_export_reads_and_replays |
| 86 | U4::test_import_stage3_export_reads_and_replays |
| 87 | U4::test_stage3_import_scan_floor_and_window |
| 88 | U4::test_stage3_import_known_floor |
| 89 | test_upgrade3 (as_of floor, stage-2 import), test_upgrade (stage-1 import), U4::test_truncated_stage3_document_is_refused |
| 90 | R4::test_random_history_export_import, Z4::test_full_size_stage4_quarter, U4::test_stage4_own_export_import_keeps_stage3_floor |
| 91 | R4::test_reset_clears_stage4_state, test_upgrade3::test_stage2_import_as_of_floor |
| 92 | X4::test_kill_keeps_stage4_writes, test_restart (carried, R19) |
| 93 | Z4::test_full_size_stage4_quarter, test_scale / test_scale2 / test_scale3 (carried) |
| 94 | F4::test_no_5xx_on_stage4_requests, test_validation (carried) |
| 95 | D (carried) and D::test_accepted_and_amended_rows |
| 96 | the auditor proves this: RUN.md read by hand (the suite starts the service with run.sh, not with RUN.md) |
| 97 | no suite test: these are the carried measurements (KL1 csp4, trap_cyc, export R15, import). They are run and reported with the verdict on the first offer |
| 98 | U4::test_import_stage3_export_reads_and_replays (as_of on every day of both documents) — added by the auditor at 83082bd, after the seal; tests unchanged |
| 99 | U4::test_stage3_import_scan_floor_and_window — added at 83082bd |
| 100 | U4::test_stage4_own_export_import_keeps_stage3_floor — added at 83082bd |

With a test: 97 (1–62, 64–95, 98–100). Without a test: 3. The digest is unchanged by the three added rows. Of these, 63 is a note that no rule requires, 96 is for the auditor to prove, and 97 is a verdict measurement.

## Rules this suite tests that the reading does not list as obligations

- After a stage-3 import, `as_of` reads on every day below the document's highest day equal what the stage-3 service answered, with the new fields null. This follows §13: "the service behaves as the exporting one would have". It is the reading's default D5, which has no obligation of its own.
- After a stage-3 import, the 14-day window never reaches below the document's highest day: a scan at H−1 is 409 even when the highest day is H+5.
- A stage-4 export of a service that imported a stage-3 document keeps both floors through export, reset and import.

## Amendment 1 (05:06, after running the suite on 4be71fa; code behaviour seen, product code not read for it)

Four tests carried mistakes of mine, which no earlier build could show because stage 3 refused these routes. One assertion went beyond the text.
- test_late::test_late_scan_before_an_amendment_uses_old_ranges, test_late::test_late_scan_keeps_section_8 and test_accept::test_refusals_and_order sent a set-up release dated day 0 after a higher day had been accepted. A 409 stale_time is the right answer (§3), so the set-up release is now dated on the current day.
- test_accept::test_accepted_until_overdue_and_weight read `known` with the ops token and expected only d1. d3 is open there too, so the read now uses the t1 token, as the as_of read above it does.
- test_known::test_known_limits_and_order expected 404 for `deployment_id=NOPE` combined with a bad `known`. No sentence orders an unknown deployment in a *query* parameter against a 422 parameter. Stage-1 §4 orders path ids only, and the accepted c609a23 also answers 422. The assertion is removed, which leaves a note only.

New digest: `ac1030057b35b15ef9ef7e46f3d802f88404158b45f91f09bdde97c98574e355`. Tests: 871, unchanged. The obligation map is unchanged.

## Unclear sentences

- None open. The `since` / `as_of` question (obligation 26) is settled by ruling S14.
- The suite does not test a malformed `deployment_id` inside an acceptance body, where 422 or 404 could both be right.
- The suite does not test a late scan naming a release dated after the scan (S10, D11).
