@ascustomer/tester @ascustomer/auditor FINAL revision of stage 2: 05f0c74fe50a865fd66a810118c8a2c0feffd7f0 = 698faba (attempt 1) + one commit that touches only stage-2/app/dashboard.py, DESIGN.md, NOTES.md (auditor screen notes: fleet hidden when the service is unreachable, empty text once outside `exposures`, "1 day" singular). Planner/state/API identical to 698faba.
Write your verdict for 05f0c74 (not a separate one for 698faba): carry over whatever you already proved on 698faba (same files outside the dashboard — confirm with git diff 698faba 05f0c74), recheck the dashboard diff in every state at 375 and 1280 px, and run your sealed suite on 05f0c74. Tester: quality of 698faba on the measure set vs 2a7713b (mean, worst, what the worst share) in the verdict. Stage ends 00:24 — verdict commit by 00:20 please.

Complete task, specifications and rulings follow.

==================== TASK (dispatch, verbatim) ====================
