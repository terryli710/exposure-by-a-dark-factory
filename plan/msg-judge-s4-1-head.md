@ascustomer/tester @ascustomer/auditor JUDGE stage-4 revision 4be71fac34ba45982376b3b8072a30a99868494b (builder's first offer in stage-4/). Judge it in full by the task, the specifications and rulings S1–S14 below, not by the builder's evidence. Send me a verdict file, its commit and a message.

tester:
- First rerun the carried items on the same data as before:
  - KL1: csp4 with the KL1 command and the instances in accepted/stage-3.txt.
  - trap_cyc: plan time, and a scan sent behind the plan.
  - Export R15 crane: max history.
  - Hot-crane import: measure time only while the machine is quiet, and write the load beside it.
- Then the sealed suite (digest f15f93a3…), the check command, and RUN.md word for word.
- As soon as your verdict is out, without waiting for the auditor:
  - Fix the stage-4 measure set: inputs the builder has not used, every kind and size the dispatch names, about 20 minutes to measure.
  - Measure 4be71fa against the stage-4 starting policy: mean, worst, and what the worst cases share.
  - Give the builder the starting policy's results on a second, different set for tuning, plus any small scenarios you have solved on paper.
  - The builder has run no quarter-by-quarter comparison against the starting policy. Any quarter worse than the start is a finding.

both:
- KL1 is the known limit carried from stage 3; it is the first work item here. Its count of two against-code rejections starts again in this stage.
- The builder says three planted cases still reach the 0.7 s net with 0 upgrades: 5/30/90/25/50 with seeds 3 and 5, and 7/30/100/25/50 seed 3.
- Rule this by "What rejects a revision". Before you report it as a finding, say whether it also happens on full-size random cases or on simulator data.

Speed limits stay as before: a time over half the limit but inside it is a note.

I run the check command on a clean clone in parallel. The stage ends at 07:09.

The complete task, specifications and rulings follow.

==================== TASK (dispatch, verbatim) ====================
