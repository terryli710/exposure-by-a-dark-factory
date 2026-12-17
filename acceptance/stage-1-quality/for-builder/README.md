# Stage-1 tuning pack (from tester)

Quarter inputs only, no test source. A quarter is the dict World(quarter, service, 1) in
challenges/exposure/test/world_1.py plays: reset, initial (what each deployment runs on day 0), days.

## tuning-set.json

14 quarters: make_quarter(seed, **sizes), with each quarter's start_loss, i.e. the loss of the spec §14
starting policy played by world_1.World. The measurement set the judge uses is disjoint from these.
Score = held.quarter_score(loss, start_loss). A quarter that loses more than start_loss is worth 0.

## scenarios/*.json: hand-built quarters with a best loss worked out on paper

| scenario | rule it isolates | §14 loss | best loss | paper |
|---|---|---|---|---|
| S1_version_choice | one upgrade can close several advisories of a package (version choice) | 40 | 0 | §14 d0 ->1.1.0 (A-2 sev40 stays): 40; d1 ->1.2.0: 0. Best: d0 ->1.2.0 closes both: 0. |
| S2_windows | windows: a deployment open only today should go first | 560 | 90 | §14 d0 fixes d01 (90>80); d02 open only on weekday 0: 80 x 7 days = 560. Best: d0 d02, d1 d01: 90. |
| S3_exploited_likelihood | exploited x10 (likelihood 900 vs 1) with a closing window | 550 | 55 | §14 d0 fixes A-2 (55>50): 50; d1 A-1 exploited, d01 closed: 500; d2 fix: 0 -> 550. Best: d0 A-1 (lik 900): 55; d1 A-2: 0. |
| S4_overdue | overdue x5: severity 90 is due day 7; its deployment is closed on day 8 | 4770 | 4430 | §14: Y(100)>X(90) days 0-7 fix 8 Ys (800+..+100=3600 incl d8 last Y), X 90x8=720, d8 X overdue & closed: 450 -> 4770. Best: X on d7: Ys 800..200 (d0-6)=3500 +200+100 = 3800, X 90x7=630 -> 4430. |
| S5_same_pair | one upgrade of a (deployment, package) closes two exposures at one slot | 60 | 50 | §14 d0 fixes A-3 (50>30): A-1+A-2 = 60; d1: 0. Best: d0 d01 closes 30+30: 50. |
| S7_compete | windows, criticality, exploitation and version choice compete for 2+1+1 slots | 240 | 60 | §14 d0 P(200), R1(90) ->1.1.0: R2 90 + Q 60 = 150; d1 Q exploited 600 fixed: R2 90; d2 R2: 0 -> 240. Best: d0 P + d03->1.2.0: Q 60; d1 Q: 0 -> 60. |

Best loss is also confirmed by exhaustive search over every plan that rules 3 and 4 allow,
with knowledge of the future (S3's best uses the advisory's likelihood, 900 vs 1).
