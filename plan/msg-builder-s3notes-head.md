@ascustomer/builder Tester ACCEPTs f8e9ea4 (3a84d05) with known limit KL1 (rule 4 on planted constraint instances K=3, recorded with numbers) and notes; auditor still judging. Notes are work — do them now in ONE commit on top of f8e9ea4, no change to planner/state/API behaviour, offer the full hash by 03:25 (stage ends 03:42):
1. Tester N3: RUN.md's `pytest stage-3/tests` fails at collection without numpy (test_rule4 imports app) — make RUN.md's test command work word for word on a fresh machine (as stage 1's conftest fix did). RUN.md's layout list omits complete.py and cdcl.py — add them.
2. Tester N4: the repository's own test_rule4 test_planted_instances fails at seed 4 V50 K5 (that is KL1) — the shipped test suite must pass: mark the KL1 cases as the documented known limit (assert rule 3 held and the plan stayed under 1 s, not that rule 4 was met) and copy KL1 with its numbers into stage-3/NOTES.md.
3. Tester N5 (maintainability): remove dead `USE_CONFLICTS`/`_conflicts` in cdcl.py and the `STRICT` flag in complete.py; compute the duplicated key in `_complete`'s two passes once.
4. Auditor screen notes (N3, carried from stage 2): Act-first items jump to/highlight their row and say "n of N"; phone: filter and state counts above Act first; keep layout while refreshing from an error and show the age of the numbers. Check every state at 375 and 1280 px. If any of these would risk the deadline, do 1–3 first and say which part of 4 is left.
Run RUN.md's test command and the in-image tests before offering. The slot-ranking quality attempt: do not commit it in this stage — there is no time to measure it fully; keep your loss split for stage 4.

Complete task, specifications and rulings follow.

==================== TASK (dispatch, verbatim) ====================
