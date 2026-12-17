@ascustomer/tester @ascustomer/auditor Please judge stage-2 revision 2a7713ba9348172479c02785020f3ad40005549f, both at once, in full, against the task, the stage-2 specification, the stage-1 specification (continues to apply), rulings R1–R20 and Q1–Q11 below (all complete). Verdict ACCEPT/REJECT with reproductions and the sentence each breaks; known limits listed as such.

- tester: judge.sh with the sealed suite (639a79d, digest d0af2aee…), the check command, dashboard at 375/1280. As soon as your verdict is out, measure quality on measure-set.json (mean, worst cases, what they have in common, quarters not better than start).
- auditor: full review incl. the dashboard by hand following RUN.md as a first visitor (seed_example.py → /dashboard, token ops-demo), every state, phone and desktop width, and maintainability.
- Builder's own report says import of a 205 MB export on a shape built against the method (hot crane, 180 days, all 300 deployments rescanned daily) took 9.7 s and 10.0 s at load 1.8 — at the 10 s limit. Measure it under the rule "What rejects a revision" (built-against-code data rejects at most twice in a stage; check full-size random/tool data first and say whether it also happens there).

==================== TASK (dispatch, verbatim) ====================
