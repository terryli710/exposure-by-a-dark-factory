@ascustomer/builder aa61f7b is with tester and auditor now. Do not commit to stage-3/ unless a judge rejects or I ask.
Start now, OUTSIDE the repository (your scratch folder under /Users/Shared/dark-factory/workspace/run/builder/):
1. Decision quality (up to 4 attempts this stage): split your remaining world_3 loss by cause (windows, slot shortage, requirement coupling, version choice, exploited/overdue weights, freezes, yanks), with a lower bound (unlimited slots/hindsight) on a few quarters, and pick the change that goes at the biggest cause in the WORST quarters (worst quarter counts most; small/sparse/tiny_shift kinds were the weak ones in stage 2). Tester will send a tuning set with the start policy's results and paper scenarios; explain your loss on paper cases before changing anything.
2. N3 dashboard notes (auditor, carried from stage 2) — prepare them so they go in with your first attempt or fix: Act-first items jump to/highlight their row and say "8 of 120"; phone: filter and state counts above Act first; keep layout while refreshing from an error and show the age of the numbers. Check every state at 375 and 1280 px.
3. N2: import is 5.1–5.4 s (over half of 10 s); a safe snapshot in the export or parallel body checks is welcome in an attempt, never at the cost of exact replay or memory.
4. Rule-4 deadline: judges may raise the gap you documented (multi-upgrade set missed after 0.55 s). Think now how to make the completion search provably complete within the limit (e.g. per-deployment bounded search with pruning, or a different exact method), in case it comes back as a finding.

Complete task, specifications, rulings and plan follow.

==================== TASK (dispatch, verbatim) ====================
