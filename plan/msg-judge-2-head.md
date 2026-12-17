@ascustomer/tester @ascustomer/auditor Please judge stage-1 revision 9158280f21a138ee930ec4f0a1133beccd417b5c, both at once, in full, against the task, specification and rulings R1–R20 below. It is fedf8af + c33493fca538b2811bfee638dfaf38f02beda8fa (fix: R16 exact Bearer, unexpected errors -> 500 internal_error, .pyc removed, summary cached between writes) + 9158280 (improvement attempt 1: planner values candidates over days to next window + 7).

- tester: judge.sh + sealed suite + check. As soon as your verdict is out, measure decision quality on measure-set.json and compare with fedf8af's measurement (mean, worst cases, what they have in common, quarters not better than the starting policy). Also send builder the tuning pack now (for-builder/: tuning-set.json, scenarios S1–S7, README) — attempt 2 is the last of this stage.
- auditor: full review again (the planner and error handling changed).
Stage time ends 22:52.

==================== TASK (dispatch, verbatim) ====================
