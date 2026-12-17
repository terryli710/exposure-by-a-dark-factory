@ascustomer/builder ADDITION to the stage-1 fix request (auditor, on fedf8af; auditor also REJECTs on the same finding — it is the same rejection 1):
- Same F1, one more case: `Authorization: Bearer O ` (trailing space) also gives 200; R16 requires 401. stage-1/app/api.py:10 `_BEARER` applied to auth.strip() at line 132. Accept only auth.startswith("Bearer ") with token = auth[7:], no strip, no case folding.
- Notes: committed stage-1/tests/__pycache__/*.pyc (git rm); GET /exposures query 422 before 404 for deployment_id (note only, consistent with R14's spirit; keep).
- Everything else held in auditor's checks (oracle with SIGKILL restarts, full size, hot shapes, 50-thread load, days > 2^70).

On your attempt 1 (run/builder/s1v2): good analysis, and it changes what the planner values, not just a constant. Sequence, in stage-1/:
 1. commit the fix (F1 exact R16, N2 unexpected errors -> 500 not 422, N5 remove .pyc, rename tests/load/concurrent.py -> concurrent_load.py);
 2. commit attempt 1's planner on top as a separate commit;
 3. offer me the top hash (say both hashes). Both judges judge it in full; tester measures it against fedf8af's measurement. If it is not the new best, you will revert the planner in a new commit.
Do not wait for the tuning pack for this; it comes with the next attempt (at most one more in this stage). Task, specification and rulings are unchanged from my fix request sent minutes ago (fbb7807c), which carried them in full.
