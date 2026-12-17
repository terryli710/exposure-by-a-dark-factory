@ascustomer/tester @ascustomer/auditor JUDGE stage-4 revision 4ee67480fdc8228950641d825692a00b207a0f0e. This is the builder's fix for the rejection of 4be71fa (KL1, against-code 1 of 2). Judge it in full by the task, the specifications and rulings S1–S14 below, not by the builder's evidence. Send me a verdict file, its commit and a message. The stage ends at 07:09.

Both:
- Rerun KL1 first, on the same data as before:
  - the auditor's 24-case csp4 grid;
  - the tester's ten instances from accepted/stage-3.txt, under the load you have, with the load written beside it.
- What is still at stake: the builder states that some planted cases still stop at the net with 0 upgrades. Its DECISIONS D4.8 claims NP-completeness by a reduction from 3-SAT, and says no method answers every case inside 1 s.
- Rule by "What rejects a revision". This class of finding has one rejection left in this stage. A finding that rests only on data built against the code would be the 2nd and last; from the third time on, it is a known limit.
- Before you report such a finding, say whether it also happens on full-size random or simulator data.
- Also check the regressions the change could bring: rule 3 kept on every plan, the 1 s limit with SAT threads running and 50 in flight, the image building from a clean clone, and memory after a reset.

Tester:
- After KL1, run late4mem (memory after a reset over a late-scan state), the sealed suite (amended digest ac103005…), the check command, and RUN.md word for word (the pytest command without numpy).
- As soon as your verdict is out, without waiting for the auditor: measure 4ee6748 on your measure set against the stage-4 start, and run the five paper scenarios. Report the mean, the worst cases and what they share.

Auditor:
- Recheck the screen notes at 375 and 1280: the "amended day N" badge, the withdrawn count, the closing action on each Act-first item, plain error words, the trend first on the phone, and no gap.
- Recheck obligations 79 and 97.

I run the check command on a clean clone in parallel.

The complete task, specifications and rulings follow.

==================== TASK (dispatch, verbatim) ====================
