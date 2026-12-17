# lead notes

## Stage 1
- opened: 2026-12-16 21:07 PST (budget 1h45 → ends 22:52)
- improvement attempts allowed: 2
- rejections: 1 (against-code-data only: 0)
- state: opened to tester+auditor; waiting for auditor reading and tester seal
- tester seal: b561617af6acb130f15523e4499db424e3fee920 digest 3227303a7f8b1c49742101114eabbf69d7fcd9242b54f8aa4cb54ec19d055cd0
- opened to builder: 21:29
- tester quality tooling ready: run/tester/stage-1-quality (offline start_loss, measure.py, scenarios S1-S7 paper-solved, memloop, judge.sh)
- offer 1: fedf8afeafc305276d666dce682555992b01c0ff at 21:44; sent to both judges
- fedf8af REJECTED by tester (9328dab): F1 R16 bearer case/space. auditor called off. fix request sent.
- auditor also REJECT fedf8af (audit/verdicts/..., same F1 + trailing space "Bearer O "); counted as the same rejection 1
- builder attempt 1 ready outside repo (run/builder/s1v2, attempt1.md): horizon next-window+7; held-out seeds 4-9 209.15M -> 180.85M (§14 403.86M). Told builder: commit fix, then attempt 1 on top, offer the top.
- offer 2: 9158280f21a138ee930ec4f0a1133beccd417b5c (fix c33493f + attempt 1) at 22:03; to both judges
- quality fedf8af (measure-set, 16q): mean 40.7, worst 8.4 (small), max loss/start 0.916; none worse than start. 274 s per run. S4 short by 70.
- auditor ACCEPT 9158280 (7972256). note: stage-1/tests/__pycache__/test_api.cpython-312-pytest-9.1.1.pyc still tracked -> builder to git rm --cached with next commit; auditor to look again
- tester ACCEPT 9158280 (7bd1a6c), 461/461, 5 planted faults caught. lead check on clean clone: stage 1 pass, claimed 1 (checks/lead-s1-9158280); accept-check exit 0. 9158280 is the fallback final. Waiting: quality of 9158280, builder attempt 2 (+ .pyc removal).
- quality 9158280 (attempt 1): mean 46.9 (+6.2 vs fedf8af 40.7), worst 8.5 (small 28693968), 0 worse than start. scarce kinds +6..14, slot-rich flat. new best.
- offer 3 / attempt 2: bcbb4a19b82483eb2b83c8326ed213e3eb8edea1 at 22:24 (preventive upgrades with spare slots; .pyc removed). called final. to both judges.
- auditor ACCEPT bcbb4a1 at 22:32
- tester ACCEPT bcbb4a1 (06021af): 461/461; quality mean 49.8 (+2.9), worst 16.3 (was 8.5), max ratio 0.837. New best, final.
- tester note N1: RUN.md test command fails at collection (tests/test_internal.py needs app + numpy). At 22:33 asked builder for a RUN.md/test-only fix (no planner/service change), deadline 22:42; judges recheck that revision; else accept bcbb4a1 and carry N1 to stage 2 item 1.
- lead check bcbb4a1: stage 1 pass, claimed 1 (checks/lead-s1-bcbb4a1); accept-check exit 0 (22:33)
- N1 fix c7e3534cfd0eda0449f3d67b90b2a7aa5b1b6d44 at 22:35 (tests/conftest.py, RUN.md, test_internal docstring); sent to both judges for recheck
- lead check c7e3534: stage 1 pass, claimed 1 (checks/lead-s1-c7e3534). accept-check pending judges verdict files.
- auditor ACCEPT c7e3534 (22:35)
- accept-check c7e3534 exit 0 (22:38). STAGE 1 ACCEPTED at c7e3534cfd0eda0449f3d67b90b2a7aa5b1b6d44. accepted/stage-1.txt written.

## Stage 2
- opened: 2026-12-16 22:39 PST (budget 1h45 -> ends 00:24)
- improvement attempts allowed: 2
- rejections: 0 (against-code-data only: 0)
- carry-over notes from stage 1 (not findings): global lock; exception path rebuild under lock; log only grows; S4 overdue timing 70 short.
- tester seal stage 2: 777b68f4653434afb1df0b9cc4c3325140452ef8 digest ab058892c080eddee86ef1711e0c52f82c66fba9fe3933178c77e20373a0f7c4 (580 tests, dashboard in Chromium 375/1280)
- rulings Q1-Q9, Q10-Q11; opened to builder 23:06
- seal amended (before code): 639a79de1275118dc6cd9d8756e5d8918552b03b digest d0af2aee8d97455b152a0393b89db145210706be7e1144f7f238542c56c2ba97
- stage-2 quality tools ready; measure-set 16q/7 kinds; tuning pack T1-T6 -> asked tester to send to builder now
- offer 1 stage 2: 2a7713ba9348172479c02785020f3ad40005549f at 23:32; builder self-reported hot-crane import 9.7-10.0 s
- tester ACCEPT 2a7713b (7dfc756); seal amendment 2 0a9ba31 digest 74ba0d0d… (own test error). import: tool data 0.3 s, random full 5.1-5.2 s (note), hot crane 9.6-11.6 s only under others load (note). quality: mean 51.9, worst 20.7 tiny_shift; T4 freeze = start (200 vs best 60).
- builder attempt 1 (scratch): freeze gap -> T4 at best; tuning set 601.1 -> 601.1 (no change); import hot crane 11.5-11.9 s (offer, load 5) -> 7.9-9.2 s. Told builder: commit freeze gap + import change, no shared greedy, offer by 00:05.
- offer stage 2 attempt 1: 698fabafb4a83719facfa67fc78312a7f61cc5e6 at 23:57 (called final). builder saw one scan > 1 s at load 9.7-11 (rerun ok).
- lead check 698faba: claimed stage 2 (checks/lead-s2-698faba)
- auditor ACCEPT 2a7713b (b9d0824). screen notes: stale fleet shown under unreachable error (DESIGN.md says none), doubled empty text, "1 days". -> builder dashboard-only fix on top of 698faba by 00:15.
- 00:00 builder offer 05f0c74 (698faba + dashboard notes). Final. Sent to both judges.
- lead check on clean clone 05f0c74: claimed stage 2 (checks/lead-s2-05f0c74/report.json). Waiting on both verdicts for 05f0c74.
- tester ACCEPT 05f0c74 (859e2c6), 580/580; quality 698faba = mean 51.9 worst 20.7 (same as 2a7713b, T4 200->60). Note: plan 0.96 s with 1229 freezes/deployment x300 (built against _next_gap) -> stage-3 item. Waiting auditor.

## Stage 3
- opened 2026-12-17 00:12 PST, ends 03:42 (3h30). Up to 4 improvement attempts. Rejections: 0 (0 against-code).
- stage 2 accepted 00:11 at 05f0c74 (accept-check exit 0). Opening sent to tester+auditor (builder told to wait for seal).
- 00:2x auditor reading 8d7cdd3 (C1-C15); rulings-3 P1-P11 sent.
- 00:26 tester seal d2bbe16 digest 39e3da1d… 698 tests. P8 corrected (§4 unknown fields 422), P12 added. 00:27 builder opened.
- tester seal amended: d811595 (P8 cases), ae60773 (obligation 117 scan of unreleased = 409 per §8); digest ae7880e1… 701 tests; no code seen.
- 01:25 builder offer aa61f7b (code db674ed). Sent to both judges; builder asked for quality analysis + N3 outside repo. N1 plan 0.07-0.1 s with 12000 freezes; N2 import 5.1-5.4 s; rule-4 completion has 0.55 s deadline (gap documented).
- lead check clean clone aa61f7b: claimed stage 3 (checks/lead-s3-aa61f7b/report.json).
- auditor partial on aa61f7b: rule-4 deadline finding confirmed with tools/trap3.py (built against method; counts as against-code). Verdict to follow.
- 01:43 tester REJECT aa61f7b (115c074): F1 int32 day overflow (always), F2 rule-4 deadline (against-code). Stage-3 rejections: 1 (against-code findings: 1 — F2, auditor+tester same). Seal amendment 3 digest 700c4704 (seen code, test bugs). Fix request sent; auditor called off -> partial.
- auditor partial aa61f7b (3536953): rule-4 search exponential on traps (20 s deadline still misses); F1 reproduced; note: scans 2.6/3.0 s during its probe (load). Passed to builder as addition.
- 02:11 builder offer 14ac806 (F1 day positions; F2 exact completion via AC + bound + search, 0.8 s net). Sent to both judges.
- lead check clean clone 14ac806: claimed stage 3 (checks/lead-s3-14ac806/report.json).
- 02:17 auditor interim: 14ac806 REJECT, G1 rule-4 net hit on planted random CSP (csp4.py). Counted against-code #2 (2 of 2). Stage-3 rejections: 2. Same finding twice -> approach change (CDCL). Tester called off -> partial.
- tester partial 14ac806: F1/F2 fixed, 701/701; second G1-class case trap_cyc.py (hard deployment starves easy pair). Passed to builder.
- auditor 2nd reason on 14ac806 (ordinary data, regression of 7cefac5): GET /summary?as_of<highest with no advisory -> 500 (UnboundLocalError xi in state._summary). Builder addressed directly. 14ac806 rejection thus also rests on ordinary data.
- auditor verdict REJECT 14ac806 (64fc3fa): summary as_of 500 (ordinary) + G1 (against-code, agrees 2 of 2). fullsize3 29243 req equal, plan max 0.085 s.
- tester: seal amendment 4 (0270a9c, seen code) digest 501caf68… 702 tests (summary as_of before advisory). Quality tools ready: measure set 12 quarters, tuning set to builder (da080b79), U1-U4. Baseline 14ac806 mean 70.0 worst 42.1 (standard-default weakest).
- 02:37 builder offer f8e9ea4 (as_of fix; CDCL completion; two-pass cheap-first). csp4 K=3 still reaches net (known limit if confirmed only on built data). Sent to both judges; builder preparing attempt 1 (prev2+N3) outside repo.
- lead check clean clone f8e9ea4: claimed stage 3 (checks/lead-s3-f8e9ea4/report.json).
- builder attempt-1 prep: prev2 a wash on tester tuning set (mean 73.49 -> 73.45, worst 59.1 -> 58.3): dropped. U1-U4 at best on f8e9ea4. Standard loss 75-78% slot shortage. Next: N3 + slot-benefit ranking variant, outside repo.
- tester ACCEPT f8e9ea4 (3a84d05) 702/702, KL1 known limit (csp4 K=3 etc; not on full-size random/simulator). Quality f8e9ea4 mean 70.0 worst 42.1; U1-U4 at best. Notes N1 trap_cyc 0.70 s + scan 0.66; N2 export 0.94 s quiet; N3 RUN.md pytest numpy; N4 own test fails KL1; N5 dead code. -> builder notes-only commit by 03:25. Quality attempt dropped for stage 3 (prev2 wash; no time).
- 02:56 auditor ACCEPT f8e9ea4 (b687495) with KL1 (9 of 37 planted instances, K<=6). accept-check 3 f8e9ea4 exit 0. Waiting notes-only commit until 03:25; else accept f8e9ea4 and carry notes to stage 4.
- 03:01 builder notes-only offer c609a23 (on f8e9ea4). Final; sent to both judges for diff recheck by 03:30.
- lead check clean clone c609a23: claimed stage 3 (checks/lead-s3-c609a23/report.json).
- tester ACCEPT c609a23 (4c173e6): 702/702, RUN.md all works, planner unchanged by diff reading; KL1 unchanged (load decides borderline: 7/100/10 hit net once).

## Stage 4 (last)
- stage 3 accepted 03:07 at c609a23 (accept-check exit 0). Opened stage 4 at 03:09, ends 07:09 (4h). Up to 4 improvement attempts. Rejections: 0 (0 against-code). Last stage: repair until accepted or 5 rejections.
- 03:13 rulings S1–S13 on auditor reading (9e19312) sent to tester and auditor (msg 18b948e0). Waiting for tester seal.
- 03:14 S13 corrected (advisory path id 404 before body), sent to tester and auditor.
- 03:15 S14 (late flag since read via as_of = exploited) sent; tester seal ETA 04:05.
- 03:26 tester sealed 4430f58 (digest f15f93a3…, 871 tests, S1–S14 applied). Stage 4 opened to builder (msg 19df136f, plan/msg-builder-4.md).
- 04:41 offer 1 4be71fa sent to both judges (bd4c43ec); builder asked to start quality outside repo (cde037f9). Lead check running.
- 04:42 lead check on clean clone of 4be71fa: "claimed stage: 4 on the shipped checks" (checks/lead-s4-4be71fa/report.json). Waiting for both verdicts.
- 05:01 builder loss analysis (outside repo, world_4 18 quarters standard): slots 79%, coupling 8.6%, failed-upgrade retry 5.1%, window wait 4.8%; overdue x5 is 48-55% of weight in dense quarters. Candidates: (a) deadline-aware ranking, (b) coupling/preventive moves, (c) learn failure/flag rates.
- 05:05 4be71fa REJECTED by auditor (KL1, csp4 5 30 90 25 50 5; 7/24 grid). Rejections stage 4: 1 (1 against-code). Same finding 3rd time -> builder told to change approach. Fix request + screen notes sent (plan/msg-fix-4a.md); tester called off on 4be71fa, asked for partial + measure/tuning sets.
- 05:07 tester partial on 4be71fa: suite amended 991306b (digest ac103005…, 871/871 pass); KL1 under load fails 9/10 stage-3 instances; RUN.md pytest fails without numpy (test_timeline); memory after reset over late-scan state up to 2.36 GiB + one OOM (note); passed to builder as addition.
- 05:19 tester quality prep done: measure set 24 quarters (4 profiles x default/largest x 3 seeds, start_loss offline) in tester/stage-4-quality/measure-set.json; tuning set 16 quarters + 5 paper scenarios sent to builder (4acf4731). 4be71fa at best on 4/5 scenarios.
- 05:33 builder status: KL1 -> SAT (Glucose4 via python-sat), grid 19/24 (was 17), tester ten 4/10; NP-completeness argument (3-SAT reduction) to DECISIONS D4.8; net 0.6 s; reset frees memory; RUN.md fix; screen notes. Offer ETA 06:25. Told: go on, best partial at net.
- 06:08 fix offer 4ee6748 (SAT completion, D4.8 NP-completeness, grid 26/30, ten 4-7/10, reset memory fixed, RUN.md, screen) sent to both judges.
