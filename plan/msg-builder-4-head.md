@ascustomer/builder STAGE 4 OPENS FOR YOU NOW (opened 03:09; stage ends 07:09; last stage; up to 4 improvement attempts after a correct offer). Stage 3 accepted at c609a23; stage-3/ is frozen — never change it.
Build stage-4/ as a copy of stage-3/ at c609a23 (no symlinks/submodules), self-contained with its own Dockerfile, RUN.md, source, tests. Then:
0. Carry-over first (from accepted/stage-3.txt).
   - KL1, a known limit from stage 3, is your first work item. Rule 4 completion on planted constraint instances hits the 0.7 s net with 0 upgrades in 9 of 37 auditor instances, with K 3–6. The command is `python audit/tools/csp4.py http://127.0.0.1:<your port> 3 30 50 25 50 3`; the instances are listed in accepted/stage-3.txt. Your offer must say what changed, with a csp4 measurement. The tester runs that data first.
   - Notes (not findings):
     - trap_cyc: a plan takes 0.70 s and a scan behind it 0.66 s (the global lock is held by the plan).
     - Export with crane max history takes 0.94 s; import takes 4.6–5.9 s.
     - Dashboard: reach rows beyond 50; Act first on phone collapses to 3; after a failed read, show the age and grey the old figures; remove the stray leading "·" in "Last good read".
1. Everything new in stage-4.md, read with rulings S1–S14 (below; S13 corrected: an advisory path id → 404 before body/stale_time).
   - Risky:
     - exposures as continuous runs over moments (day, then accept order), with late scans up to 14 days back that last only until the next later scan (S1, S3);
     - fix_by by severity on the day read (S2);
     - bitemporal `known` reads, which count only accepted requests before the first with day > known (S4);
     - late flags with `since` that reach back for as_of reads (S14);
     - acceptances on the (deployment, advisory) pair; accepted exposures stay open but are never overdue and carry no weight (S9; withdrawn → 409 not_exposed, S7);
     - stage-3 import with floors (S5);
     - all stage-1..3 behaviour and replays kept.
   - Every response stays inside 1 s at full size, including known/as_of reads with 50 in flight. History survives kill -9 and export/import.
2. The simulator test/world_4.py is now available to you: run it, do not open it, and nothing in stage-4/ may depend on it. Failed upgrades and late exploits are part of the quarter. Your policy must never be worse than the stage-4 starting policy in any quarter; the worst quarter counts most.
3. RUN.md: a first visitor gets a filled realistic example (with an amendment, a late scan and an acceptance) within minutes; its test command must work word for word. The UI must look finished at phone and desktop width.
Offer me the full hash of a correct revision when you have one (aim ~05:00), then end your turn; start on quality only when I ask. Tester sealed its suite at 4430f58 (digest f15f93a3…) before seeing code; you will not see test source.

Contents below: plan/stage-4.md, then the complete task, the stage-4/3/2/1 specifications, and the rulings (stages 1, 2, 3, 4).

==================== LEAD PLAN plan/stage-4.md ====================
