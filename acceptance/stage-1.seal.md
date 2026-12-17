# Stage 1 acceptance suite — seal

Written from the stage-1 specification, the auditor's reading (audit/stage-1.md at 0d873ce) and the rulings
(plan/rulings-1.md, R1–R18). No product code existed or was seen when this was sealed (21:28 PST).

**Digest (SHA-256 over the suite): `3227303a7f8b1c49742101114eabbf69d7fcd9242b54f8aa4cb54ec19d055cd0`**

How to recompute, in the suite folder (tester's working directory `stage-1/`):
`shasum -a 256 $(ls | LC_ALL=C sort) | shasum -a 256`

| file | sha256 |
|---|---|
| conftest.py | c5744c963e2d36a59ff2c5bac83bf75883ecac063112da73c677525989cf1116 |
| lib.py | 0675f4213093fdbc3d192b4605e769bbe99537dd202da940977fd3bc26f04408 |
| run.sh | 333cd828f045b757beb030cb752b96dd196f31d1764b4a9025d4ef31ece708db |
| test_auth.py | 6161a773ebc4daef90f5738a4f1a182179314004e204b1f34a272748d1287db4 |
| test_concurrency.py | 7ada0135d352713b2968b15461d4a0677275bae8fd7449fa87a58fc92fd63c21 |
| test_domain.py | 6b3e676f1f804079b09d113f6ebe55a9afa519f6df1ed89f696a055e3a71c049 |
| test_idempotency.py | f3c99bbed80746c64b2c417fa6829a13a8a87ffcaa052ab2a3d83b366248e163 |
| test_random.py | 2e1a6fb9b251cd5e55f40849dd357cca865e8067d1957e2629be47800c9df23d |
| test_restart.py | ae94dbee47b3fa04b2c410c504968e872e0f81bf1701cb9807d23b3859ea7017 |
| test_scale.py | 5d8851928aa2ee18de42be7cb1d3653943ac9513b86d59e818c91d803f99700a |
| test_transfer.py | 18af0c9ba609bc9d139b525d1ddddbde23e7b9d0488705462390f23fddee90b2 |
| test_validation.py | bce5ed7cdeb226ce52508eb12a28242d7582dd36ba405b5bbb72e84c4b7a4a33 |

Size: 92 test functions, 466 test cases after parametrisation. `run.sh <stage-folder>` builds the folder, starts
two containers (`--cpus 2 --memory 3g`, `-e PORT=9123`, ports 18300/18301), checks the 60 s start limit, runs the
functional group on one and restart + full-size groups on the other side by side, exits non-zero on failure.
Full-size tests: (a) random data at every volume limit over 180 days, plans each day checked against rules 3/4,
50 simultaneous requests of each read kind, export/import at size; (b) a shape built against the method: 300
deployments × 30 packages all in window every day, 600 advisories × 10 ranges, equal weights everywhere, closing
versions deep in the release list, 180,000 open exposures, risk > 2^31. Every request timed against 1 s (10 s reset/import).

Test names below are `file::function`. V=test_validation, A=test_auth, D=test_domain, I=test_idempotency,
T=test_transfer, RND=test_random, RS=test_restart, C=test_concurrency, S=test_scale.

## Obligation map (audit/stage-1.md numbering)

1. runs = latest scan; nothing before first scan — D::test_scan_replaces_and_orders, RND::test_random_sequence_matches_model
2. nothing but a scan changes runs — D::test_nothing_but_scan_changes_runs, RS::test_kill_after_each_write_kind, T::test_export_import_roundtrip
3. exposed exactly while in range — RND::*, D::test_range_boundaries, S::* (model comparison)
4. plan only in-window deployments — D::test_plan_windows_mod_7, RND::*, S::* (Model.check_plan on every plan)
5. plan only packages run — D::test_plan_rules_versions, RND::*, S::*
6. only released, strictly newer — D::test_plan_rules_versions, RND::*, S::*
7. at most slots — V::test_plan_slot_limits, D::test_plan_fills_slots_rule4, RND::*, S::*
8. one per (deployment, package) — D::test_plan_rules_versions, RND::*, S::*
9. rule 4 (R13) — D::test_plan_fills_slots_rule4, D::test_plan_fewer_when_nothing_closes, D::test_nothing_but_scan_changes_runs, RND::*, S::*
10. fix_by never changes — D::test_change_weights_windows_and_fix_by, D::test_open_close_reopen_and_version_move, RS::test_kill_after_each_write_kind, T::test_export_import_roundtrip, RND::*
11. exact arithmetic, big days (R8) — D::test_large_day_exact (2^53+1, 2^64+5), S::test_full_size_built_against_method (risk > 2^31)
12. rules under concurrency/retries — C::* , I::*
13. out of scope — nothing to test (no obligation visible from outside)
14. Dockerfile/RUN.md — run.sh builds the Dockerfile; following RUN.md word for word is the judging step (tester step 2, auditor)
15. PORT honoured — run.sh starts with -e PORT=9123 and maps it
16. healthy within 60 s, also after restart — run.sh start check; lib.hard_restart (asserts ≤ 60 s) in RS::*
17. runs within 2 CPU / 3 GiB at full size — S::* inside `--memory 3g` (a kill fails the test via container check)
18. 50 in flight — C::test_different_keys_parallel_one_success, C::test_parallel_scans_match_model, C::test_parallel_stale_race, S::_reads (50 per read kind)
19. 1 s per request, 10 s reset/import — S::* (Timed.check)
20. no outbound network — not testable with a published port here; covered by the isolated check command (`--mode isolated`) — auditor's to prove
21. survives restart — RS::test_kill_after_each_write_kind
22. SIGKILL: sent responses stay true — RS::test_kill_after_each_write_kind, RS::test_kill_during_concurrent_writes
23. full data volume at once — S::test_full_size_random_180_days, S::test_full_size_built_against_method
24. day validation each endpoint — V::test_bad_day_each_endpoint, V::test_advisory_bad_numbers
25. day from request, not clock — D::test_summary_day_is_request_day_not_clock
26. stale_time changes nothing, each endpoint — D::test_stale_time_each_endpoint_changes_nothing, A::test_order_stale_before_state
27. equal day accepted — D::test_equal_day_accepted
28. day rises only with 200/201 — D::test_day_rises_only_with_success, I::test_repeat_before_stale, C::test_parallel_stale_race
29. reset → day 0 — V::test_reset_clears_state
30. d mod 7 — D::test_plan_windows_mod_7
31. version syntax — V::test_release_bad_version, V::test_release_version_wrong_type, V::test_release_good_version, V::test_scan_and_range_bad_version
32. numeric compare — D::test_range_boundaries, D::test_plan_rules_versions, V::test_bad_ranges (1.10.0 vs 1.9.0)
33. range boundaries — D::test_range_boundaries
34. introduced ≥ fixed → 422 — V::test_bad_ranges
35. package name — V::test_bad_package_name, V::test_good_package_name
36. id pattern — V::test_bad_advisory_id, V::test_good_advisory_id, V::test_reset_invalid_changes_nothing, D::test_exposure_query_validation
37. string order — D::test_exposure_order_and_paging, D::test_scan_replaces_and_orders
38. health — V::test_health, run.sh
39. error shape — lib.err (every refusal checked), A::test_error_shape
40. malformed/missing/type/range → 422 — V::test_body_validation, V::test_malformed_body, V::test_advisory_bad_numbers
41. unknown field at each level — V::test_body_validation, V::test_bad_ranges, V::test_reset_invalid_changes_nothing
42. unknown path id → 404 — A::test_unknown_path_ids
43. check order — A::test_order_token_first, A::test_order_forbidden_before_path, A::test_order_path_before_body, A::test_order_body_before_stale_and_state, A::test_order_reuse_before_stale, A::test_order_stale_before_state
44. reset replaces → 204 — V::test_reset_clears_state, every fixture
45. invalid reset → 422, nothing changes — V::test_reset_invalid_changes_nothing (25 variants), V::test_reset_malformed
46. reset clears keys and token history — V::test_reset_clears_keys_and_token_history, V::test_reset_clears_state
47. 401 cases — A::test_unauthenticated (6 header variants × 11 endpoints); R16 exact scheme — A::test_bearer_exact (amendment 1)
48. 403 matrix — A::test_caller_matrix (4 callers × 11 endpoints)
49. other team → 404 — A::test_team_sees_only_own_deployment
50. /tokens answer, no token repeated — A::test_new_team_token, A::test_new_role_token
51. unknown team 404, token_taken — A::test_token_unknown_team, A::test_token_taken
52. once held stays taken — A::test_token_taken, T::test_export_import_roundtrip
53. old token 401, new acts — A::test_new_team_token, A::test_new_role_token
54. feed/scanner new tokens (R1) — A::test_new_role_token (role and flag forms)
55. exactly one designator — A::test_token_both_or_neither
56. release 201 shape — V::test_release_good_version, D::test_release_and_duplicate
57. already_released — D::test_release_and_duplicate
58. unknown_release — D::test_scan_unknown_release_applies_nothing, I::test_replay_of_refusal
59. release validation — V::test_release_bad_version, V::test_bad_package_name, V::test_body_validation
60. advisory 201 shape — D::test_advisory_shape_and_exploited
61. 1..10 ranges, missing keys (R11) — V::test_bad_ranges, V::test_good_ranges_limits
62. severity/likelihood ranges (R7) — V::test_advisory_bad_numbers, V::test_advisory_number_limits
63. package need not be released — D::test_advisory_without_release_and_publication_opens
64. already_exists — D::test_advisory_shape_and_exploited, C::test_different_keys_parallel_one_success
65. publication opens exposures — D::test_advisory_without_release_and_publication_opens, RND::*
66. exploited 200 — D::test_advisory_shape_and_exploited
67. already_exploited, unknown 404 — D::test_advisory_shape_and_exploited, A::test_unknown_path_ids
68. GET advisory — D::test_advisory_shape_and_exploited, A::test_caller_matrix, RND::* (final comparison)
69. scan 200 — D::test_scan_replaces_and_orders
70. replace / empty list — D::test_scan_replaces_and_orders
71. duplicate package 422 — V::test_scan_duplicate_package
72. unknown_release applies nothing — D::test_scan_unknown_release_applies_nothing
73. deployment shape — D::test_scan_replaces_and_orders
74. package order — D::test_scan_replaces_and_orders
75. last_scan_day — D::test_scan_replaces_and_orders, D::test_unchanged_scan_updates_last_scan_day
76. unknown deployment 404; scanner/feed GET 403 — A::test_unknown_path_ids, A::test_caller_matrix
77. change validation — V::test_body_validation (changes rows)
78. change from its day on: record, weights, plans — D::test_change_weights_windows_and_fix_by, RND::*
79. change keeps fix_by — D::test_change_weights_windows_and_fix_by
80. partial change keeps the other field — D::test_change_record_and_partial
81. opened_day by scan and by publication — D::test_open_close_reopen_and_version_move, D::test_advisory_without_release_and_publication_opens
82. closes on scan — D::test_open_close_reopen_and_version_move
83. reopen = new exposure (R12) — D::test_open_close_reopen_and_version_move (also same day)
84. version move inside ranges keeps exposure — D::test_open_close_reopen_and_version_move
85. exposure fields — D::test_advisory_without_release_and_publication_opens, RND::*
86. fix_by table — D::test_fix_by (100, 90, 89, 70, 69, 40, 39, 0)
87. exploited flag, old and new exposures — D::test_exploited_and_overdue_flags
88. overdue boundary, moves with day — D::test_exploited_and_overdue_flags
89. order (tuple, not joined string) — D::test_exposure_order_and_paging (d1 vs d1-x)
90. team sees own only — D::test_exposure_order_and_paging, RND::*
91. deployment_id filter — D::test_exposure_order_and_paging, D::test_deployment_filter_empty, A::test_team_sees_only_own_deployment
92. limit 1..500 default 100 — D::test_default_limit_100, D::test_limit_bounds_ok, D::test_exposure_query_validation
93. after — D::test_exposure_order_and_paging, D::test_exposure_query_validation
94. has_more — D::test_exposure_order_and_paging, D::test_default_limit_100
95. paging while state changes — D::test_paging_while_state_changes
96. plan shape — D::test_plan_shape_and_one_per_day
97. slots bounds — V::test_body_validation, V::test_plan_slot_limits
98. already_planned — D::test_plan_shape_and_one_per_day, C::test_different_keys_parallel_one_success
99. plan changes nothing run — D::test_nothing_but_scan_changes_runs
100. plan uses changes — D::test_change_weights_windows_and_fix_by, D::test_plan_before_change_same_day_stays
101. empty plan — V::test_plan_slot_limits, D::test_plan_shape_and_one_per_day
102. closes iff version outside ranges — Model.check_plan (D, RND, S)
103. carried-out plan closes — D::test_carried_out_plan_closes, RND::*, S::test_full_size_random_180_days
104. weight formula — D::test_exploited_and_overdue_flags, D::test_change_weights_windows_and_fix_by, RND::*, S::*
105. summary shape, 403 others — D::test_exploited_and_overdue_flags, V::test_reset_clears_state, A::test_caller_matrix
106. summary counts exact — D::test_exploited_and_overdue_flags, D::test_severity_zero_weight, RND::*, S::*
107. summary moves with day only — D::test_exploited_and_overdue_flags
108. key required, 1..200 — I::test_key_required, I::test_replay_same_response_no_second_effect (lengths 1, 200)
109. GET/_test need no key — I::test_get_needs_no_key, every reset/export call
110. replay, no second effect — I::test_replay_same_response_no_second_effect (7 endpoints)
111. refusal replayed (R4) — I::test_replay_of_refusal, I::test_replay_of_stale_refusal, T::test_export_import_roundtrip
112. reuse → 409 — I::test_reuse_different_body_or_path, A::test_order_reuse_before_stale
113. keys per caller, survive token change — I::test_keys_scoped_to_caller, I::test_keys_scoped_team_token_rotation
114. repeat before stale — I::test_repeat_before_stale, T::test_export_import_roundtrip
115. repeat after restart — RS::test_kill_after_each_write_kind
116. same key in parallel — C::test_same_key_parallel_one_effect
117. different keys, one success — C::test_different_keys_parallel_one_success
118. export JSON — T::test_export_import_roundtrip
119. import behaves as exporter — T::test_export_import_roundtrip, T::test_export_needs_no_token_and_import_is_repeatable
120. foreign document → 422, nothing changes — T::test_import_foreign_document, T::test_import_reset_document, T::test_import_truncated_export
121. no token; export 1 s, import 10 s at size — T::* (no token), S::* (timed)
122. §14 policy is not a requirement — no test (quality measured separately with the simulator)
123. RUN.md by a stranger — judging step (tester step 2), auditor's to prove
124. no screen at stage 1 — nothing to test
125. (added by auditor, 58f1587) parallel mixed days: refusals exactly stale_time, nothing changes, highest day = highest accepted — C::test_parallel_stale_race
126. (added, 58f1587) after SIGKILL during parallel writers, retry with original key gives first outcome — RS::test_kill_during_concurrent_writes
127. (added, 58f1587) reset body / truncated export imported → 422, nothing changes — T::test_import_reset_document, T::test_import_truncated_export

**Counts:** 127 obligations (125–127 added by the auditor after the seal; suite unchanged, same digest); 120 with at least one test; 7 without (13, 14 RUN.md part, 20, 122, 123, 124 — none
observable from outside or n/a; 20 is covered by the isolated check command, and 14/123 by the judging procedure).

## Rules the suite tests that the reading does not list as such
- §3 under concurrent requests: 50 parallel requests with mixed days — refused ones are exactly `stale_time`, change
  nothing, and the highest day ends at the highest accepted (C::test_parallel_stale_race).
- §2 + §12 restart in the middle of work: after SIGKILL during 8 parallel writers, a retry with the original key of a
  request whose answer never arrived must end as 201 (not `already_released`), i.e. effect and remembered response
  are stored together (RS::test_kill_during_concurrent_writes).
- §13 a reset body and a truncated export are documents the service did not produce → 422 (T::test_import_reset_document).

## Sentences found unclear
- §12 + §2: whether a retry after a crash of a request whose response was never sent must replay 201. Suite reads yes
  (atomic effect + key record). Lead may rule otherwise.
- §13 "a document the service did not produce": only detectable for documents outside the service's format; the suite
  uses garbage, `{}`, `[]`, a reset body, a two-key reset-like document and a truncated export.

## Amendment 1 (21:50 PST, after seeing code of fedf8afeafc305276d666dce682555992b01c0ff)

**New digest: `b33c9d20aa5fdd424d58ef6cf0a1fd4674b75cf3977247e107640016c8fb0a96`** (461 cases, 93 functions; 127 obligations,
120 with a test, unchanged). Code had been seen when this was written.

| file | sha256 |
|---|---|
| lib.py | e4467689a6bb12375357b350c88d12788df0cb48cba5566e7680e8a8731289a9 |
| test_auth.py | a3c553081271928d5661b178784882395ccc0404541864852dedd38802c8224d |

(other files unchanged)

1. Oracle fix (tester's error, not the revision's): the model did not raise the highest accepted day on a 201 plan
   (§3 "The highest accepted `day` rises only with a `200` or `201` response"). Affected R::test_random_sequence_matches_model[4],
   SC::test_full_size_random_180_days, SC::test_full_size_built_against_method (summary `day`).
2. Client limitation: httpx refuses to send the header value `Bearer ` (trailing space); that variant moved from
   A::test_unauthenticated to A::test_bearer_exact, which sends header values byte for byte.
3. Added A::test_bearer_exact (obligation 47, ruling R16 "exactly `Bearer ` followed by the token; anything else → 401"):
   `Bearer `, `Bearer`, `bearer <tok>`, `BEARER <tok>`, `Bearer  <tok>` (two spaces), `Bearer<TAB><tok>` → 401.
   Leading/trailing whitespace variants are not tested (HTTP strips optional whitespace around field values).
