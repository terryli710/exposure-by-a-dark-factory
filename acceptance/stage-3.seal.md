# Stage-3 acceptance suite — seal

- Suite: `tester/stage-3/` (stage-1 and stage-2 tests stay in force, adapted to records with `requires` and `via`), 702 tests; 121 of them are new for stage 3: test_requires 61, test_asof 50, test_upgrade3 8, test_scale3 2, and 1 in test_restart.
- Digest (SHA-256 of the file list):
  `501caf681dac5711e5c4cd078a09de1552b8cd52aa02d88059057339726c894b` (amendment 4; the earlier digests are below)
  computed with `cd stage-3 && find . -type f -not -path "*/__pycache__/*" -not -path "*/.claude/*" | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256`
- Run: `run.sh <stage-folder>`. Group A runs the functional tests and the dashboard; group B runs restart and full size (scale, scale2, scale3). The suite has a 600 s watchdog.
- Written from stage-3.md, rulings P1–P11 and the auditor's reading at 8d7cdd3. No code had been seen. I had not opened test/world_3.py or held.py.
- Stage-2 fixtures were exported by the accepted 05f0c74 (fixtures/gen_s2_fixtures.py: s2_small, s2_random, s2_full).

## Obligation map (audit/stage-3.md, 1–116)

Short names used below:
- **R** = test_requires.py
- **A** = test_asof.py
- **U3** = test_upgrade3.py
- **S3** = test_scale3.py
- **RS** = test_restart.py::test_kill_keeps_requirements_and_history
- **old** = stage-1/2 tests kept in force

| # | Tests |
|---|---|
| 1 | R test_release_record_shows_requires |
| 2 | R test_release_record_shows_requires (10 accepted), test_bad_requires_is_422[eleven] |
| 3 | R test_bad_requires_is_422[null, object, string, number] |
| 4 | R test_bad_requires_is_422[no-package, no-range, entry-not-object, entry-ecosystem-key, entry-version-key, entry-extra-key] (P8 corrected) |
| 5 | R test_bad_requires_is_422[bad-name, empty-name, name-65, name-not-string] |
| 6 | R test_requirement_is_on_the_own_ecosystem, test_via_stays_within_an_ecosystem |
| 7 | R test_bad_requires_is_422[self] |
| 8 | R test_bad_requires_is_422[duplicate] |
| 9 | R test_bad_requires_is_422[range-null, range-list, range-missing-fixed, range-extra-key]; both bounds null accepted in test_via_shapes (Q with no bounds) |
| 10 | R test_bad_requires_is_422[bound-not-plain, bound-wren-pre-in-plain, heron-bad-bound, wren-not-semver, crane-bad-bound, bound-65]; heron bounds and a 64-character bound accepted in test_release_record_shows_requires |
| 11 | R test_bad_requires_is_422[not-increasing, equal-bounds, heron-equal-bounds, crane-not-increasing] |
| 12 | R test_release_record_shows_requires (never-released), test_via_shapes (ghost) |
| 13, 14 | R test_release_record_shows_requires (order as requested, bounds as written) |
| 15 | R test_release_with_requires_replays (heron 1.0.0 vs 1.0 → already_released) |
| 16 | R test_release_with_requires_replays (replay, idempotency_key_reuse); RS (after a kill) |
| 17 | R test_release_with_requires_replays (a 422 is not remembered under its key); R test_bad_requires_is_422 (release created afterwards) |
| 18 | R test_via_shapes (far: requirement does not hold; worker requires an unrun package) |
| 19 | R test_via_shapes, the plain plan tests |
| 20 | R test_via_follows_the_running_version_and_scans (yank, then via unchanged) |
| 21 | R test_via_follows_the_running_version_and_scans (heron 2.0.0 vs 2.0) |
| 22 | through plans (37–47) and via |
| 23–31 | R test_via_shapes (single, chain, diamond, repeats, middle not listed, unrun requirement, cycle without a top-level package → [], cycle with a top-level, edge whose range does not hold (P1), top-level removed (T2)) |
| 32 | R test_via_follows_the_running_version_and_scans (opened_day and fix_by kept) |
| 33 | R test_via_stays_within_an_ecosystem |
| 34 | R test_via_shapes (AL and AL2 on libz) |
| 35 | R test_via_with_team_and_ecosystem_filters; A test_history_matches_oracle_every_day (limit 1 pages) |
| 36 | R test_random_requirements (oracle); A test_random_history |
| 37–41 | R test_worked_example_*, test_requirement_on_unrun_package_blocks, test_requirement_on_upgraded_package, test_one_day_upgrades_are_checked_together, test_set_must_repair_a_broken_requirement_it_touches; oracle check of every plan in test_random_requirements and S3 |
| 42, 43 | oracle Model.check_plan in R test_random_requirements (×8), U3 random, S3; old test_plans2 |
| 44, 45 | R test_broken_requirement_elsewhere_does_not_block, test_set_must_repair_a_broken_requirement_it_touches |
| 46 | R test_worked_example_three_slots[plain, wren, heron, crane], test_worked_example_ten_slots |
| 47 | R test_worked_example_two_slots[1, 2], test_worked_example_yanked_fix (T3) |
| 48 | R test_worked_example_three_slots in all four ecosystems; R test_rule4_shared_slots_with_requirements |
| 49–53 | R test_rule4_shared_slots_with_requirements, test_worked_example_three_slots, test_requirement_on_upgraded_package (1 slot → [], 2 → set); exhaustive rule-4 search in R test_random_requirements |
| 54 | no test needed (no rejection) |
| 55 | R test_rule4_frozen_and_out_of_window_contribute_no_set |
| 56, 57, 59 | the oracle's rule-4 search (R random ×8, U3 random); old test_plans2 |
| 58 | R test_rule4_frozen_and_out_of_window_contribute_no_set, test_worked_example_yanked_fix |
| 60 | S3, both tests: every plan timed ≤ 1 s at full volume with up to 10 requirements per release; dense chain shape |
| 61, 62 | old test_plans2, test_idempotency; R uses _ups on every plan |
| 63 | A test_as_of_bounds_after_reset, test_history_matches_oracle_every_day, test_as_of_past_day_before_any_advisory |
| 64 | A test_bad_as_of_is_422 (×33), test_repeated_as_of_is_422 |
| 65 | A test_highest_day_rises_only_with_accepted_requests, test_as_of_bounds_after_reset |
| 66, 67, 87 | A test_as_of_check_order |
| 68 | A test_history_matches_oracle_every_day (as_of = highest equals no as_of) |
| 69–75, 78–80 | A test_history_by_hand, test_history_matches_oracle_every_day, test_random_history (×4, closing and reopening included), test_past_via_uses_releases_published_by_then |
| 76, 77, 116 | A test_history_matches_oracle_every_day (team, deployment_id, ecosystem, limit 1 pages); S3 (ecosystem, after and as_of together) |
| 81 | A test_as_of_does_not_change_state, test_same_day_requests_after_a_read_are_included |
| 82, 83 | S3 test_full_size_requirements_and_history (180 days, 50 in flight per read kind with as_of, ≤ 1 s, against the oracle) |
| 84 | RS (kill); A test_history_survives_export_import; S3 (full size) |
| 85 | S3 (export ≤ 1 s and import ≤ 10 s at full size with history) |
| 86, 88–92 | A test_history_by_hand, test_history_matches_oracle_every_day, test_random_history |
| 93–97 | U3 test_import_small_stage2_export, test_import_random_stage2_export_then_continue, test_import_full_size_stage2_export, test_stage2_import_then_requires |
| 98–100 | U3 test_stage2_import_as_of_floor |
| 101 | U3 test_stage2_import_as_of_floor (reset); A test_history_survives_export_import (stage-3 export, no floor) |
| 102 | old test_upgrade (stage-1 import). The floor for it is **not tested** (P6: not a rejection ground) |
| 103 | U3 test_truncated_stage2_export_is_refused, test_truncated_stage3_export_is_refused; old test_upgrade |
| 104 | A test_history_survives_export_import; old test_upgrade test_stage2_export_import_roundtrip |
| 105–108 | quality, measured outside the verdict (start_loss with the P10 tie-break) |
| 109, 110 | measured first on the stage-3 offer (freeze2.py N1, hot-crane import N2); notes, not suite tests |
| 111, 112 | notes, not suite tests |
| 113, 114 | old test_dashboard, unchanged (375 and 1280 px, test ids, ops token, no external host). How `via` is shown is checked by reading the screenshots at the verdict |
| 115 | the whole stage-1/2 suite, kept, with records adapted for `requires` and `via` |

**Totals.** Of the 116 obligations:
- 109 have tests.
- 8 have none: 54 and 108 (nothing to test); 105–107 (quality); 109–112 (measured or noted at the verdict, not in the suite).
- 1 is covered only in part: 102 (stage-1 floor, per P6).

## Rules my suite tests that the reading does not list
- A release published after a deployment's scan changes `via` from that day on. As of an earlier day, the running version had no release and required nothing: A test_past_via_uses_releases_published_by_then.
- §2 restart in the middle of work, with requirements and history: RS.

## Sentences I found unclear
- "package order" for `via` is taken as string order (§3 "Names"), as in the reading's C11.

## Amendment 1 (00:29)
- Lead corrected P8: any key in a requirement entry other than `package` and `range`, `ecosystem` included, is 422.
- Added three cases to test_bad_requires_is_422: entry-ecosystem-key, entry-version-key and entry-extra-key.
- New digest `bc8d11d8e63dda37745f47790cfb39d90607e8708761008fbd408f1011836efc`; 701 tests.
- No product code had been seen.
- Auditor's 117 is covered by A test_past_via_uses_releases_published_by_then, and 118 by RS (audit 1a33a03), as are both rules of P12.

## Amendment 2 (00:40)
- Auditor corrected obligation 117 at 9e40caa. A scan of a version never released is 409 unknown_release (stage-1 §8), so a deployment cannot run a version before its release exists.
- Two tests wrongly expected such a scan to be accepted:
  - A test_past_via_uses_releases_published_by_then now has the release with requires on day 4 and the first scan running it on day 5. The scan on day 3 is 409 unknown_release. As of days 2–4, via is [libz]; as of day 5 and after, it is [app]; opened_day stays 2.
  - R test_via_follows_the_running_version_and_scans now expects the scan of heron app 3.0 (never released) to be 409 unknown_release, with via unchanged.
- The oracle (lib.py Model.scan) now asserts that every scanned version is released. A test that breaks this rule fails with "TEST BUG, not a finding".
- New digest `ae7880e120b2643bfe18960cb4d13eb23b262d6ea03faaa55361d8fed02e1008`; still 701 tests.
- No product code had been seen.

## Amendment 3 (after code was seen: judging aa61f7b)
- Three test bugs found while judging aa61f7b. Each failure was correct service behaviour.
  - A test_random_history now scans only versions that have been released (stage-1 §8: otherwise 409 unknown_release), and a change always has 1–3 windows (an empty list is 422).
  - U3 test_import_small_stage2_export: the replay now uses each caller's newest token. A token that was later replaced correctly gets 401.
- No test was weakened; every expected answer is unchanged.
- New digest `700c4704fdcb3e1a23d6a25bbd0dcd74f77e52d9b9f36e3eb49948be8603a42b`; still 701 tests.

## Amendment 4 (after code was seen: judging 14ac806 and reading auditor verdict 64fc3fa)
- A hole: the suite missed the auditor's finding 1 on 14ac806. `GET /summary?as_of=<past day>` answered 500 while no advisory existed; my as_of tests always posted an advisory first, or used only day 0.
- Added A test_as_of_past_day_before_any_advisory. It sends releases, a scan and a change on days 1–4 with no advisory, then reads `/summary`, `/exposures` (ops and team) and `/deployments/d1` with as_of 0–4. Every read must answer 200 with nothing open. It reads them again after an advisory arrives on day 5.
- It enforces the sentence: "GET /exposures and GET /summary accept an as_of query parameter: a day, an integer from 0 to the highest accepted day".
- Checked: it fails on 14ac806 (internal_error) and passes on aa61f7b, where all 50 test_asof tests pass.
- No other test changed.
- New digest `501caf681dac5711e5c4cd078a09de1552b8cd52aa02d88059057339726c894b`; 702 tests.
