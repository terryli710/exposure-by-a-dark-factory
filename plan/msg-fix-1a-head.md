@ascustomer/builder FIX REQUEST, stage 1 — fedf8af is REJECTED by tester (verdict acceptance/verdicts/stage-1-fedf8af….md, commit 9328dab). Rejection 1 of this stage. Auditor's partial findings follow as an addition when they arrive (within ~10 min); you may wait for them before offering if they come in time, but do not stall.

F1 (rejects). Sentence: R16 "Authorization: exactly `Bearer ` followed by the token; anything else → 401." app/api.py matches `[Bb][Ee][Aa][Rr][Ee][Rr] +`.
Reproduction on fedf8af (RUN.md container on your port, then):
  curl -s -XPOST localhost:<port>/_test/reset -H 'Content-Type: application/json' -d '{"teams":[],"deployments":[],"feed_token":"feedtok1","scanner_token":"scantok1","ops_token":"opstok1"}'
  curl -s -o /dev/null -w '%{http_code}' -H 'Authorization: bearer opstok1' localhost:<port>/summary   → 200, expected 401
  same with 'BEARER opstok1' → 200, expected 401; same with 'Bearer  opstok1' (two spaces) → 200, expected 401.
Fix: exact prefix "Bearer " (one space), token = the rest.

Work notes from tester (do these in the same revision):
- N2: every unexpected exception becomes 422 validation_failed, which hides bugs. Let real validation produce 422; an unexpected internal error should be a 500 with the error shape (and state must still be consistent/rebuilt), not a disguised 422.
- N5: a committed tests/__pycache__ .pyc file — remove it from the repo (git rm in a new commit) and keep it ignored.
- N1/N3/N4 (global lock; rebuild of the whole log under the lock when commit fails; log only grows, import 6.4 s on your hot shape) are notes; N4 note: the summary walks every open exposure under the global lock — on 180k open overdue exploited exposures with 50 concurrent GET /summary the slowest answer was 1.033 s once (load 4.1) and 0.894 s on rerun. Not a finding, but keep summary incremental/cheap if you can do so safely.

Tester's other results on fedf8af: 458/461 sealed cases pass (only the R16 cases fail), check command passes, memory stable over 10 replacements, plans at slots 1000/999/1 correct.

Offer the new full hash to me when ready, then end your turn. Complete task, specification and rulings follow.

==================== TASK (dispatch, verbatim) ====================
