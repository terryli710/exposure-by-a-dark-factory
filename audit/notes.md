# auditor notes
- Stage 1 opened 21:07. Wrote audit/stage-1.md (124 obligations, A1-A18 ambiguities, S1-S22 sequences). No code yet.
- Rulings read (plan/rulings-1.md R1-R18). Oracle at audit/tools/oracle.py updated for R1 forms. Waiting: builder revision hash from lead.
- Open findings: none.
- Ports 18400-18499; containers named auditor-*; --cpus 2 --memory 3g.
- When revision arrives: fresh clone, build, check obligations vs own model (python oracle in audit/tools/), full-size run, restart/kill -9, write verdict audit/verdicts/stage-1-<hash>.md.

## Stage 1 verdict state
fedf8af judged: REJECT (only finding: Bearer leniency vs R16, api.py:10). Notes N1-N5 in verdict file. Verdict committed under audit/verdicts. If a new revision arrives: re-run edges.py (auth section), oracle.py one seed with restarts, RUN.md by hand.

## 9158280 judged: ACCEPT (R16 fixed; planner/summary-cache/500 path verified). Verdict committed. Containers removed. Next: wait for lead; if a later stage-1 revision, re-run oracle with restarts + edges auth + fullsize.

## bcbb4a1 judged: ACCEPT (preventive planner step rules 3/4 verified by oracle seeds 21-23 + fullsize 7,8; plan <= 71 ms at worst shape; pyc gone). Containers removed. Waiting for lead.

## c7e3534 judged: ACCEPT (app/ and Dockerfile identical to bcbb4a1; RUN.md test commands work by hand: 14 passed + 3 in-image). Containers removed. Waiting for lead.

## Stage 2 (opened 22:39 PST, ends 00:24)
- State: read the spec; audit/stage-2.md committed at a44c465 (114 obligations, B1-B20, T1-T13). Ambiguities sent to lead+tester (message c1f0fb8b).
- Waiting for: plan/rulings-2.md, tester seal, builder revision hash (builder starts after the tester's seal, from c7e3534 code).
- To do on a revision: git archive the hash into auditor/revN, build image, run on 18400 (--cpus 2 --memory 3g, name auditor-*); extend tools/oracle.py + edges.py for ecosystems (plain/wren/heron/crane orders), yanks, freezes, shared slots, stage-1 import (export from a c7e3534 container, import into stage 2, replay old keys byte-equal); full-size run; kill/restart; concurrency; fuzz; RUN.md by hand + real browser dashboard (phone+desktop, all states, screenshots in audit/screens/stage-2/); verdict audit/verdicts/stage-2-<fullhash>.md.
- No open findings yet.
- Rulings Q1-Q9 (plan/rulings-2.md) all match my defaults B1-B19; no change to audit/stage-2.md needed. (f) token in URL is only a note. Still waiting for the tester's seal and a builder revision hash.
- Added obligations 115 (select starts at "" after open) and 116 (375 px no sideways scroll, controls and summary-risk in viewport) from the tester's seal 777b68f.
- Q10 (refresh uses the token that last opened successfully + current filter; token edited after opening is used only by open; assumption, not a rejection ground) and Q11 (375 px: no horizontal page scroll, all controls inside the viewport; rest judged by hand at 1280 px) received. Seal 777b68f; builder started stage-2/ from c7e3534 (022813c).
- Full stage-2 spec text is in /Users/Shared/dark-factory/workspace/run/auditor/spec2_msg.txt (extracted from room-messages.json message 2fe05a6f).
- audit/tools/vers.py (7770515): own grammars + orders of plain/wren/heron/crane, fixed tables, crane cross-check by a second loop implementation; `python3 -I vers.py` prints "selftest ok".
- NEXT (before a revision arrives): oracle2.py = oracle.py + ecosystem field, yanks, freezes, shared slots (rule 3/4 with vers.py), stage-1 import; edges2.py for version pairs over HTTP (release uniqueness, scan lookup, yank, ranges) and the 64-char limit; dashboard walk script (playwright) + RUN.md by hand.

## 2a7713b verdict (done)
ACCEPT written (verdicts/stage-2-2a7713b...). Evidence: oracle2 seeds 1-4,11,12; fullsize2; edges2/3; imp1; rt2; conc; hot2 import 10.3-10.9 (23:45, load 4-5), 8.75-9.1 (23:52), 7.7 (23:57); random 6.0-6.6 s; dashboard pw2/3/4 screenshots. Notes: stale fleet under unreachable error, doubled empty text, "1 days".
## 698faba (final candidate, stage-2 attempt 1) - to judge
Diff vs 2a7713b: planner.py (_next_gap counts to next unfrozen window day), state.py (open exposures held as opened_day; fix_by/version derived on read), tests, docs. Watch: R12/Q2 exposure identity, overdue, fix_by after change (criticality not fix_by), export/import incl stage-1 import and replay, scans at full size under load (builder saw >1 s once at load 10). Plan: repeat oracle2 seeds + restarts, fullsize2, imp1, rt2, conc, hot2 import (2 runs 10 min apart, load written), dashboard main task at both widths.
Tools: audit/tools/dash_*.py (pw scripts need df-harness-runner, URL port 18400), hot2.py URL hot|random DAYS [ECO], imptime.py.
