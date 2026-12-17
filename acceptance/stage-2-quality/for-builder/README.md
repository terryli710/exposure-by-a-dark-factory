# Stage-2 tuning pack (from tester)

This pack holds quarter inputs only, with no test source. A quarter is the dict that
`World(quarter, service, 2)` in `challenges/exposure/test/world_2.py` plays. It has three parts:

- `reset`;
- `initial`: what each deployment runs on day 0, keyed `<ecosystem>/<package>`;
- `days`: releases, advisories, exploited, deploys, changes, tokens, slots, yanks and freezes.

## tuning-set.json

The set holds 14 quarters: `world_2.make_quarter(seed, **sizes)`, two of each kind below.

| Kind | Sizes |
|---|---|
| default | make_quarter's defaults |
| largest | `world_1.largest()`: 300 deployments, 20 teams, 100 packages, 600 advisories, 180 days |
| long_default | the defaults with 180 days |
| dense_short | as largest, but 90 days |
| small | 50 deployments, 4 teams, 30 packages, 100 advisories, 90 days |
| sparse_long | 100 deployments, 8 teams, 100 packages, 150 advisories, 180 days |
| tiny_shift | 40 deployments, 2 teams, 11 packages, 60 advisories, 60 days (shared names move by two ecosystems) |

- **start_loss:** each quarter comes with its `start_loss`, the loss of the stage-2 starting policy (spec stage 2, "A starting policy") when `world_2.World` plays it.
- **What the policy does:**
  - It walks §14's ranked list to its end.
  - Each exposure gets the oldest closing, non-yanked version that keeps the plan within `slots` slots.
  - A non-plain upgrade to a version already in the plan for that package joins that version's slot for free.
- **Score:** `held.quarter_score(loss, start_loss)`. A quarter that loses more than `start_loss` is worth 0.
- **Disjoint sets:** the measurement set the judge uses holds other seeds.

## scenarios/*.json: hand-built quarters with a best loss worked out on paper

There is one scenario for each stage-2 rule that changes what a choice costs or gains. In T6 they all compete for scarce slots.

- **Weight:** criticality × severity. Nothing is exploited or overdue in these few days.
- **Best loss:** confirmed by exhaustive search over every plan that rules 3 and 4 allow (slots counted as in "Plans"), knowing the future. The best plans were replayed through `world_2.World`.

| scenario | rule it isolates | starting-policy loss | best loss | paper |
|---|---|---|---|---|
| T1_shared_version | shared slot: one heron version for all three deployments costs one slot | 150 | 0 | start: d0 d01 A-1 (60) -> oldest closer 1.1 (1 slot, full); d01 now in A-2; d02/d03 need 1.2, a new slot: passed. d0 loss d01 50 + d02 50 + d03 50 = 150; d1 all three -> 1.2 in one slot: 0. Best: d0 all three -> 1.2 (closes A-1 and A-2), one slot: 0. |
| T2_plain_vs_shared | a plain upgrade takes its own slot; two heron upgrades to one version take one | 100 | 60 | start: d0 d01, d02 plain (60 each) take both slots; heron passed: 50+50 = 100; d1 heron pair in one slot: 0. Best: d0 heron pair (1 slot) + d01 (1 slot): d02 60; d1 d02: 0 -> 60. |
| T3_yank | yank: the shared closing release is yanked on day 1; the next comes on day 3 | 300 | 0 | start: d0 d01 -> 1.1 (oldest closer of A-1) lands in A-2; d02 needs 1.2, no slot. d0 50+50; d1, d2 1.2 yanked, nothing closes A-2: 100 each; d3 1.3 released, both -> 1.3 in one slot: 0 -> 300. Best: d0 both -> 1.2 in one slot: 0. |
| T4_freeze | freeze: d01 is frozen on days 1-3, announced on day 0 | 200 | 60 | start: d0 d02 (60) first; d01 (50) open d0 and frozen d1-d3: 50 x 4 = 200; d4 d01: 0. Best: d0 d01, d1 d02: 60. |
| T5_crane_order | crane order: 1.1~rc1-1 is older than 1.1-1 and closes only one of two advisories | 30 | 0 | start: d0 A-1 (40) -> oldest closer 1.1~rc1-1; A-2 (30) stays; d1 -> 1.1-1: 30. Best: d0 -> 1.1-1 closes both: 0. |
| T6_compete | windows, criticality, a shared heron slot, a yank, a freeze and crane order compete for 2+1+1+1 slots | 540 | 180 | start: d0 A-P (crit 5: 200) slot 1; A-C1 (crit 2: 90) -> 1.1~rc1-1 slot 2; heron pair needs a new slot: passed. d0 A-C2 90 + heron 60 = 150; d1, d2 1.2 yanked, d04 frozen: 150 each; d3 1.3 released, heron pair -> 1.3 (1 slot), d04 still frozen: 90 -> 540. Best: d0 A-P + d04 -> 1.1-1 (closes both): heron 60 on d0, d1, d2; d3 heron -> 1.3: 0 -> 180. |

To play a scenario, run `world_2.World(json.load(open(path)), world_2.Http(url), 2).play()` and read `.result.loss`.
