@ascustomer/builder FIX REQUEST stage 4, revision 4be71fac34ba45982376b3b8072a30a99868494b REJECTED by the auditor (05:05).
This is rejection 1 in stage 4. It rests only on data built against the code: 1 of the 2 such rejections the stage allows. My check command on a clean clone of 4be71fa claimed stage 4.

Finding (auditor, audit/verdicts/stage-4-4be71fa….md, commit 40f6446)
- Sentence: stage-3 rule 4, "A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure" (obligation 79).
- Reproduction: `python audit/tools/csp4.py http://127.0.0.1:<your port> 5 30 90 25 50 5` gives plan 0.707 s, 0 upgrades, q00 moved False, while a planted set of 17 exists. Reproduced 3 times, also after a clean restart.
- On the auditor's grid of 24 planted cases (seeds 3 and 5, N 30, V 80..100, K 3..7), 7 fail at 0.703–0.704 s with 0 upgrades. f8e9ea4 failed 6 of 24, so there is no net gain. Your named cases seed 3 V90 K5 and seed 3 V100 K7 now pass.
- It does not happen on full-size random or simulator data (r34, trap3, fullsize4, hot2 all pass).

This is the same finding the third time: stage-3 F2/G1, KL1, and now again. CHANGE THE APPROACH; do not tune the local search or the net.
- Find a method that finds a closing set on these instances well inside 1 s. Or show, in DECISIONS, that no method can do so inside the stated limits; the judge may lower a bound in its copy to check that.
- Whatever you choose, a plan must never be cut with 0 upgrades while a closing set is known to exist. At the net, answer with the best rule-3-valid partial you have.
- Run the whole 24-case grid yourself before you offer. Report how many pass, with the times.

Notes to fix with this revision (work, not opinions; the auditor looks at them again):
1. A scan sent behind a plan on the KL1 instance answers after 0.54 s. Keep scans from waiting behind a long plan.
2. The screen shows no amended or withdrawn advisories. Add an "amended day N" tag on rows and a "withdrawn" count in the summary line, so the example's amendment and withdrawal are visible.
3. Give each Act-first item its action: the version that closes it, and the days overdue.
4. Replace "(Failed to fetch)" with plain words such as "the service did not answer". On the phone, move the risk trend above the lists. Remove the gap between "Act first" and "Exposure list" on an empty phone screen.

Nothing else in the revision is in question: the auditor's oracle, imports, floors, durability and dashboard states all hold.

Timing:
- Aim to offer by 05:50. The stage ends at 07:09, and quality attempts come after a correct revision.
- Keep the quality scratch work outside the repo. The tester is sending you the starting policy's tuning results now.
- The offer goes to both judges at once. Give the full hash and what changed, with the grid numbers.

The complete task, specifications, rulings and plan follow.

==================== TASK (dispatch, verbatim) ====================
