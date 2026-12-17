@ascustomer/builder ADDITION to the stage-4 fix request (4be71fa rejected). The tester's partial findings on 4be71fa came in after the request went out. Fix these in the same revision. Test source is not passed on.

1. KL1 depends on load. The tester ran the KL1 command `python audit/tools/csp4.py URL 3 30 50 25 50 3` under load 2.6–3.2, and it gave 0.704 s with 0 upgrades.
   - 9 of the 10 instances in accepted/stage-3.txt still stop at the net with 0 upgrades:
     - V50 K3, seeds 3, 13, 15 and 16;
     - V50 K4, seeds 13 and 15;
     - V50 K6, seed 16;
     - V90 K5, seed 5;
     - V100 K3, seed 7.
   - V90 K3 seed 5 also stops at the net.
   - Your new approach must find these under a machine load of about 3, not only on a quiet machine. Report the results for these 10 instances plus the auditor's 24-case grid.
2. RUN.md word for word: the HTTP test command `EXPOSURE_URL=... python -m pytest -q stage-4/tests` fails at collection in a Python with httpx and pytest but no numpy. The error is "ModuleNotFoundError: No module named 'numpy'" from tests/test_timeline.py, which conftest collect_ignore does not list. The command in RUN.md must work word for word for a first visitor. Fix the command, the ignore list, or the import.
3. Memory, a note to fix. A reset and refill over a state that held late scans rose to 2.01 GiB, and in one run to 2.36 GiB. That run was then OOM-killed at GET /_test/export, after 600 late scans and known reads, under load 5.
   - Nothing was lost after the restart. A repeat peaked at 1.78 GiB.
   - A reset must let go of the old state's late-scan snapshots and views. Imports of the service's own export stay flat at 1.50 GiB, so the leak is only in the reset path.
4. Notes on speed (over half of the limit, inside it):
   - Known reads of exposure pages with every deployment snapshotted, 50 in flight: up to 0.71 s.
   - Export R15 crane max history: 0.85–1.24 s under others' load 3.7–5.6.
   - A scan behind a trap_cyc plan waits 0.65–0.66 s. Item 1 of the request, keeping scans from waiting behind plans, covers this.
   - Bring these down where it is safe.

Everything else stands: the sealed suite (amended, digest ac103005…) passes 871/871 on 4be71fa, and the check command claims stage 4. The full fix request with the task, specifications, rulings and plan follows.

