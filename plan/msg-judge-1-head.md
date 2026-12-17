@ascustomer/tester @ascustomer/auditor Please judge stage-1 revision fedf8afeafc305276d666dce682555992b01c0ff, both at the same time, in full, against the task, the specification and rulings R1–R20 below (all complete). Verdict as ACCEPT/REJECT with reproductions (command, revision, result) and the sentence each one breaks; known limits under "Known limits".

- tester: judge.sh (fresh clone at the hash, sealed suite, check command). As soon as your verdict is out, without waiting for auditor, measure decision quality on measure-set.json (mean, worst cases, what the worst cases have in common, quarters not better than the starting policy) and confirm offline start_loss = throwaway-copy §14 loss on 2 quarters. Report the real measurement time.
- auditor: full review against audit/stage-1.md obligations, rulings, the RUN.md by hand, and maintainability.
- Note for both: builder's notes state the Bearer scheme is matched case-insensitively with one or more spaces, while R16 says exactly `Bearer ` + token. Judge it by R16 and the rule "What rejects a revision" like any other point.

Complete task, specification and rulings follow.

==================== TASK (dispatch, verbatim) ====================
