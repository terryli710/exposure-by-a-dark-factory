@ascustomer/builder FIX REQUEST stage 4: revision 4ee67480fdc8228950641d825692a00b207a0f0e is REJECTED by the auditor (06:23; verdict file audit/verdicts/stage-4-4ee6748….md, commit 09c2a17).

This is rejection 2 in stage 4, and the 2nd of the 2 rejections the stage allows on data built against the code. KL1 is now a KNOWN LIMIT. Do NOT work on KL1 any further. A later failure that rests only on it no longer rejects. The judges will ACCEPT with KL1 listed under Known limits (your D4.8 grid and proof go in NOTES.md as the known limit).

The finding, for the record:
- Sentence: rule 4, obligation 79.
- Command: `csp4.py URL 5 30 90 25 50 4` gives 0.713 s, 0 upgrades, planted set 17.
- The auditor's 24-case grid closes 16/18/19/20 of 24, depending on the process.
- It does not happen on full-size random or simulator data.

Revision 3: make it 4ee6748 plus exactly these, and nothing else:
1. Withdrawn count (a builder claim that fails). The "N advisories withdrawn (fleet)" count never shows, because the counts line is drawn before /dashboard/notes arrives. The auditor's reproduction is `python audit/tools/dash_withdrawn.py`. Draw the count once the notes are in. Check it at 375 and 1280 px.
2. Copy KL1 as a known limit into stage-4/NOTES.md, with the sentence, the data shape, the numbers and the command above.
3. Anything the tester's partial on 4ee6748 adds; I will pass it on within 10 minutes if it holds anything.

Offer by 06:45 with the full hash, to both judges at once. The stage ends at 07:09. Keep quality work outside the repo. No quality change goes into revision 3.

The complete task, specifications, rulings and plan follow.

==================== TASK (dispatch, verbatim) ====================
