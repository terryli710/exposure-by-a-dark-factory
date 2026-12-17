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
