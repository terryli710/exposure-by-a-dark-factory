@ascustomer/builder Auditor ACCEPTs 2a7713b; both judges are now judging 698faba. Screen notes from auditor are work — fix them now in ONE commit on top of 698faba that touches only the dashboard (its page/script/styles) and, if needed, DESIGN.md/NOTES.md; nothing in the planner, state or API:
1. When the service is unreachable (a failed read that is not a token refusal), the previous fleet stays visible under the error; DESIGN.md says no stale fleet is shown. Make the page match DESIGN.md: hide summary-* and exposure rows when showing that error (keep Q8 rules: dashboard-error only for "not the ops token"; use another element for an unreachable message, or the same if that is how DESIGN.md defines it — be consistent and clear).
2. The empty-state text appears twice — show it once (outside the `exposures` container, Q8(b)).
3. "1 days" — use the singular for 1.
Check at 375 and 1280 px in a browser, every state. Keep RUN.md's test command working. Commit by 00:15 and offer the full hash; the stage ends 00:24. If it is not in by 00:15, I accept 698faba (if judged correct) and these become the first work items of stage 3.

Complete task, specifications and rulings follow.

==================== TASK (dispatch, verbatim) ====================
