# Stage 2 acceptance suite — seal

Digest: `d0af2aee8d97455b152a0393b89db145210706be7e1144f7f238542c56c2ba97` (amended; first seal ab058892…f7c4 at 777b68f)
Computed in `tester/stage-2/` as `find . -type f -not -path "*/__pycache__/*" | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256`
over 25 files: chains.py conftest.py fixtures/{gen_s1_fixtures.py,s1_full.json.gz,s1_random.json,s1_small.json} lib.py run.sh
test_{auth,concurrency,dashboard,domain,eco,idempotency,plans2,random,restart,scale,scale2,transfer,upgrade,validation,versions,yank_freeze}.py versions.py.

Sealed before any stage-2 code existed. No stage-2 product code seen. world_2.py and held.py not opened.

- **Tests:** 580 collected. 121 are new for stage 2; the stage-1 tests stay in force, with records now carrying `"ecosystem"`.
- **How it runs:** `run.sh <stage-folder>` builds the folder and starts two containers, `tester-s2a` and `tester-s2b`, each with 2 CPU and 3 GB.
  - On s2a: the functional tests, then the dashboard tests. The dashboard tests run Chromium in the `df-harness-runner` image, on s2a's network, at 375 px and 1280 px width.
  - On s2b: the restart tests and the full-size tests.
  - Exits non-zero on any failure.
- **Fixtures:** the stage-1 export fixtures came from the accepted stage-1 service at c7e3534 (Q7), made with `fixtures/gen_s1_fixtures.py`.
- **How the suite was checked:**
  - Through a stand-in proxy in front of c7e3534: the plain-only paths passed, including the full-size stage-1 import, the small and random imports, and the replays.
  - Against a stand-in dashboard page: the dashboard tests passed on a correct page. Each of four planted page faults was caught: JSON numbers losing precision, an external stylesheet, the fleet not hidden after a failed open, and sideways overflow at phone width.

Key to the map below:

| Short name | File |
|---|---|
| E | test_eco |
| V | test_versions (orders from chains.py) |
| P | test_plans2 |
| YF | test_yank_freeze |
| U | test_upgrade |
| D | test_dashboard |
| S2 | test_scale2 |
| S1 | test_scale |
| RS | test_restart |
| Dm | test_domain |
| Va | test_validation |
| A | test_auth |
| I | test_idempotency |
| C | test_concurrency |
| Tr | test_transfer |
| Rn | test_random |

## Map: audit/stage-2.md (a44c465) obligations → tests

1. E::test_release_records_carry_ecosystem, E::test_scan_entry_without_ecosystem_is_plain, E::test_advisory_and_exposure_records
2. E::test_unknown_ecosystem_rejected_everywhere[*] (release, advisory, scan entry, yank), E::test_exposures_ecosystem_filter_invalid[*], E::test_exposures_ecosystem_repeated_is_422
3. E::test_same_name_in_two_ecosystems_are_two_packages
4. E::test_same_name_in_two_ecosystems_are_two_packages, E::test_advisory_and_exposure_records, P::test_random_ecosystem_sequences[0-5]
5. E::test_scan_twice_same_package_in_ecosystem_is_422, E::test_same_name_in_two_ecosystems_are_two_packages
6. E::test_scan_release_must_exist_in_its_ecosystem
7. E::test_release_records_carry_ecosystem, E::test_advisory_and_exposure_records, E::test_plan_upgrade_records_carry_ecosystem, YF::test_yank_answer_names_release_as_released, Dm/I/Va (stage-1 records with ecosystem)
8. E::test_packages_order_ecosystem_then_name, P::test_random_ecosystem_sequences (packages_record)
9. E::test_exposures_ecosystem_filter (limit, after, deployment_id, team, has_more), E::test_exposures_ecosystem_filter_invalid, S2 (filtered reads at full size)
10. E::test_advisory_id_unique_across_ecosystems
11. E::test_exposures_ecosystem_filter, P::test_random_ecosystem_sequences (all pages against the oracle)
12. V::test_versions_of_another_ecosystem_rejected, V::test_invalid_versions_rejected[*], YF::test_yank_body_validation
13. V::test_longer_than_64_rejected[wren,heron,crane]
14. V::test_invalid_versions_rejected (1, null, list in release, range, scan), YF::test_yank_body_validation, Va::test_release_version_wrong_type
15. V::test_same_version_other_text_is_already_released[*]
16. V::test_order_through_exposures (scans use another spelling), V::test_records_keep_text_as_written
17. V::test_records_keep_text_as_written, V::test_respelled_scan_keeps_exposure
18. YF::test_yank_answer_names_release_as_released, P (check_plan requires released text), U::test_import_* (replays)
19. V::test_range_bounds_same_version_rejected[*], V::test_order_through_exposures[*]
20. V::test_invalid_versions_rejected[plain], V::test_versions_of_another_ecosystem_rejected, Va::test_release_bad_version
21. V::test_valid_versions_accepted[wren] (chains.py VALID_EXTRA)
22. V::test_invalid_versions_rejected[wren]
23. V::test_order_through_exposures[wren]
24. V::test_order_through_exposures[wren]
25. V::test_order_through_exposures[wren] (numeric newer than alphanumeric, prefix older)
26. V::test_same_version_other_text_is_already_released[wren], V::test_respelled_scan_keeps_exposure, V::test_order_through_exposures[wren]
27. V::test_valid_versions_accepted[heron]
28. V::test_invalid_versions_rejected[heron]
29. V::test_order_through_exposures[heron]
30. V::test_order_through_exposures[heron], V::test_same_version_other_text_is_already_released[heron]
31. V::test_order_through_exposures[heron]
32. V::test_order_through_exposures[heron]
33. V::test_valid_versions_accepted[crane]
34. V::test_invalid_versions_rejected[crane]
35. V::test_same_version_other_text_is_already_released[crane], V::test_order_through_exposures[crane]
36. V::test_order_through_exposures[crane], V::test_same_version_other_text_is_already_released[crane]
37. V::test_order_through_exposures[crane]
38. V::test_order_through_exposures[crane]
39. V::test_order_through_exposures[crane]
40. P::test_shared_slot_example, P::test_one_slot_many_deployments[*]
41. P::test_plain_upgrade_takes_own_slot
42. P (every plan through Model.check_plan), P::test_slots_count_distinct_versions, S2::*, U::test_import_random_stage1_export_then_continue
43. P (check_plan), S2
44. P::test_upgrade_must_be_newer_by_order_not_text, P::test_rule4_frozen_and_yanked_are_not_candidates, YF::test_no_plan_upgrades_to_yanked, YF::test_frozen_deployment_not_upgraded, P::test_random_ecosystem_sequences
45. P::test_one_slot_many_deployments (zero-cost joins), P::test_shared_slot_example, P::test_rule4_frozen_and_yanked_are_not_candidates, P random, S2
46. Nothing to test: no rule (B10). The oracle allows it.
47. P::test_random_ecosystem_sequences (plans carried out by scan, exposures against the oracle)
48. E::test_plan_upgrade_records_carry_ecosystem, P::W.plan (day, slots)
49. P::test_plain_upgrade_takes_own_slot (slots 0), Va::test_plan_slot_limits, P random (already_planned)
50. Dm::test_nothing_but_scan_changes_runs, P random (packages_record)
51. YF::test_yank_answer_names_release_as_released, YF::test_yank_auth
52. YF::test_yank_answer_names_release_as_released, YF::test_parallel_yanks_and_equal_releases
53. YF::test_yank_refusals
54. YF::test_yank_refusals, YF::test_parallel_yanks_and_equal_releases
55. YF::test_yank_body_validation[*]
56. YF::test_yank_retries, A/I (caller-scoped keys)
57. YF::test_yank_check_order
58. YF::test_no_plan_upgrades_to_yanked, YF::test_yank_does_not_change_stored_plans
59. YF::test_no_plan_upgrades_to_yanked (scan may report it), YF::test_yank_refusals
60. YF::test_yank_check_order (stale), Dm stale tables
61. P::test_rule4_frozen_and_yanked_are_not_candidates
62. YF::test_freeze_answer_and_callers
63. YF::test_freeze_body_validation[*], YF::test_freeze_bounds_inclusive_and_large
64. YF::test_freeze_answer_and_callers, YF::test_freeze_check_order
65. YF::test_freeze_retries (remembered 404, caller-scoped key)
66. YF::test_frozen_deployment_not_upgraded, YF::test_freeze_bounds_inclusive_and_large
67. YF::test_freeze_bounds_inclusive_and_large (identical freezes), YF::test_frozen_deployment_not_upgraded
68. YF::test_frozen_deployment_not_upgraded, P random
69. YF::test_freeze_future_and_planned_days
70. YF::test_frozen_deployment_not_upgraded, P random (exposures and summary against the oracle)
71. YF::test_freeze_check_order
72. YF::test_freeze_answer_and_callers (other team's = unknown, same answer)
73. U::test_import_small_stage1_export, U::test_import_random_stage1_export_then_continue
74. U::test_import_* (every completed response replayed, key reuse with another body → 409)
75. U::test_import_small_stage1_export (heron libz beside plain libz)
76. U::test_import_small_stage1_export, U::test_import_random_stage1_export_then_continue
77. U::test_truncated_stage1_export_is_refused[*], Tr::test_import_foreign_document[*], Tr::test_import_truncated_export, Tr::test_import_reset_document. A changed-bytes stage-1 export is the auditor's to prove (HMAC is internal).
78. U::test_stage2_export_import_roundtrip
79. U::test_import_full_size_stage1_export (≤ 10 s), S1/S2 (export and import timed at full size)
80. U::test_import_small_stage1_export (crane junk replaced), Tr
81. YF::test_yank_retries, YF::test_freeze_retries, I/C (stage-1 endpoints)
82. RS::test_kill_keeps_ecosystems_yanks_and_freezes, RS::test_kill_during_concurrent_writes
83. YF::test_parallel_yanks_and_equal_releases
84. P::test_random_ecosystem_sequences[0-5], S2::test_full_size_ecosystems_180_days, Rn
85. D::test_dashboard_needs_no_token
86. D::test_open_shows_fleet / test_wrong_tokens / test_ecosystem_filter_and_refresh (every non-origin request refused and reported), D::test_static_page_names_no_other_host
87. D::* (every element located by testid; select tag checked)
88. D::test_open_shows_fleet (nothing summary-/exposure- visible before open), D::test_wrong_tokens_show_error_and_nothing_else
89. D::test_open_shows_fleet[phone,desktop] (day and due beyond 2^64, exact text)
90. D::test_wrong_tokens_show_error_and_nothing_else[phone,desktop] (empty, unknown, feed, scanner and team tokens; failed open after success)
91. D::test_open_shows_fleet, D::test_wrong_tokens_show_error_and_nothing_else
92. D::test_open_shows_fleet (five option values, initial "")
93. D::test_ecosystem_filter_and_refresh
94. D::rows_match (children are exactly the rows, in API order), D::test_empty_fleet_then_odd_ids
95. D::test_empty_fleet_then_odd_ids
96. D::rows_match
97. D::rows_match, D::test_empty_fleet_then_odd_ids (`2:0.9~rc1+x-1`, `1!0.3`)
98. D::rows_match (fix_by beyond 2^64)
99. D::rows_match (exploited, overdue and open rows; exploited and overdue together shows exploited)
100. D::test_ecosystem_filter_and_refresh
101. First 50 only: D::rows_match. The "page says there are more" part is a note (no sentence requires it).
102. D::test_empty_fleet_then_odd_ids (zeros, empty container). The look is judged by hand from screenshots.
103. Only partly testable (ids and versions shown as text, D::rows_match). The rest is the auditor's to prove.
104. D::test_open_shows_fleet: no sideways scrolling of the page, and controls inside the viewport at 375/1280. Overlap, readability and keyboard are judged by hand from the screenshots.
105. Auditor's to prove (RUN.md by hand). Also checked by hand at the verdict.
106. Auditor's to prove (look). Screenshots saved by D.
107. Auditor's to prove.
108. A note (Q8f). The auditor proves it from the source.
109. D::test_wrong_tokens_show_error_and_nothing_else
110. run.sh: build, `-e PORT`, 2 CPU / 3 GB, healthy ≤ 60 s. RS covers restart. RUN.md is followed by hand at the verdict.
111. S2::test_full_size_ecosystems_180_days, S2::test_full_size_built_against_slot_grouping, S1::*
112. S2::test_full_size_ecosystems_180_days (100 packages across 4 ecosystems, 3000 releases, 600 advisories x 10 ranges, 300 x 30)
113. A, Va, Dm, I, C, Tr (stage-1 suite in force)
114. Not a test (decision quality is measured outside the verdict).

**Summary: 114 obligations. 107 have a test (some only in part: 77, 103, 104, 110). 7 have none: 46, 105, 106 and 114 are not testable from outside or need no test; 101, 107 and 108 are notes or the auditor's to prove.**

## Tested here, not listed in the reading
- After a successful open, the `exposures-ecosystem` select starts at "" (every ecosystem).
- At 375 px, the controls and `summary-risk` sit inside the viewport.

## Sentences I found unclear (reading used)
- "dashboard-refresh … keeping the token": if the token field is edited after a successful open, the suite does not say whether refresh uses the field or the token that opened. Not tested.
- Dispatch, "clear in every state, at phone and desktop width": read as no sideways scrolling of the page at 375 px. That part is tested; the rest is judged by hand.

## Amendment 1 (before any stage-2 code was seen)
The auditor added obligations 115 and 116 (audit/stage-2.md at 6d0b2db) from the rules I reported. Only
`test_dashboard.py` changed. The test count is unchanged: 580.
- 115. D::test_open_shows_fleet (the select is "" after the first open). D::test_wrong_tokens_show_error_and_nothing_else now also checks that the select is "" after failed opens followed by a successful one.
- 116. A new helper `_fits` checks both rules: scrollWidth <= innerWidth, and the controls inside the viewport. It runs at 375 and 1280 px in three places:
  - before open (token, open);
  - in the error state (token, open);
  - after open (token, open, refresh, select, summary-risk). This is in test_open_shows_fleet, and also in test_wrong_tokens after a failed-then-successful open.
- Checked on the stand-in page: 9/9 passed.

**Summary now: 116 obligations; 109 with a test, 7 without (unchanged).**

## Amendment 2 (after code was seen: revision 2a7713b)
`test_yank_freeze.py::test_yank_refusals` had one wrong line. It expected `POST /yanks {"package": "libz", "version": "2.0.0"}` (plain) to be 422,
but `2.0.0` is a plain version (stage-1 §3 "MAJOR.MINOR.PATCH"; stage-2 "plain: As §3"). Never released in plain, it is
409 unknown_release ("A version that has not been released is 409 unknown_release"), which is what 2a7713b answers. The line now
expects 409 unknown_release, and a new line expects `"2.0"` (not a plain version) to be 422 validation_failed. Only that file changed.
The test count is unchanged: 580. The obligation map is unchanged.
**New digest: 74ba0d0d2687a9eaceaa21ec53860c6514d58a7f07aa80ccab4b0fdc44493d85** (25 files, same command as above).
