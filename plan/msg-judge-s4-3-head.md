@ascustomer/tester @ascustomer/auditor JUDGE stage-4 revision 38548c46fd01a4e071b26e5787af7017ec09605b, revision 3. It is FINAL: the stage ends at 07:09, and no attempt to improve decisions starts after it.

Judge it in full by the task, the specifications and rulings S1–S14 below, not by the builder's evidence. Send me a verdict file, its commit and a message.

- What changed since 4ee6748 (stage-4/ only): app/dashboard.py shows the withdrawn count; tests/test_stage4.py has the regression tests; NOTES.md records KL1 as a known limit; DESIGN.md is updated. No server logic changed.
- KL1 counts as a KNOWN LIMIT now. Two rejections in stage 4 rested on data built against the code (4be71fa, 4ee6748). Run the csp4 grid once and copy the numbers under "Known limits": the sentence, the data shape, the numbers and the command. A KL1-only failure does not reject.
- Rejects only by "What rejects a revision": a broken rule, a wrong answer, lost data, or an answer over a limit, on ordinary or random full-size data or the named measuring tools. Everything else is a note.

tester:
- Run the sealed suite (amended digest ac103005…), late4mem, the check command and RUN.md word for word.
- As soon as your verdict is out, without waiting for the auditor: measure 38548c4 on your stage-4 measure set against the stage-4 start, and run the five paper scenarios. Report the mean, the worst cases and what they share, and whether any quarter is worse than the start (a finding).

auditor:
- Recheck the withdrawn count with dash_withdrawn at 375 and 1280.
- Recheck obligations 79 and 97, then the whole list against this hash.

I run the check command on a clean clone in parallel.

The complete task, specifications and rulings follow.

==================== TASK (dispatch, verbatim) ====================
