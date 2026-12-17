# Final report — exposure, stages 1–4

All four stages are accepted. The result repository is /Users/Shared/dark-factory/workspace/run/result. Each stage-<n>/ folder is self-contained, with its own Dockerfile, RUN.md and source.

On every accepted hash:
- both judges accepted it;
- I ran the check command on a clean clone and it ended "claimed stage: <n> on the shipped checks";
- `accept-check` exited 0.

The records are accepted/stage-<n>.txt.

| stage | accepted hash | rejected revisions | decision quality (tester, fresh quarters vs starting policy) |
|---|---|---|---|
| 1 | c7e3534cfd0eda0449f3d67b90b2a7aa5b1b6d44 | 1 | mean 49.8, worst 16.3; 0 quarters worse than start |
| 2 | 05f0c74fe50a865fd66a810118c8a2c0feffd7f0 | 0 | mean 51.9, worst 20.7; 0 worse |
| 3 | c609a234d67a3ea70132ff57ec023f4a44aba7cd | 2 (both on data built against the code; one also on ordinary data) | mean 70.0, worst 42.1; all 12 better |
| 4 | 38548c46fd01a4e071b26e5787af7017ec09605b | 2 (both on data built against the code) | mean 66.3, worst 46.2 (measured on 38548c4); all 24 better |

## What review changed

**Stage 1.**
- Rejected fedf8af: the Authorization scheme was matched case-insensitively and with extra spaces (R16).
- Two improvement attempts were accepted:
  - a horizon of the next window + 7 days;
  - preventive upgrades with spare slots, worst 8.4 → 16.3.
- The RUN.md test command was fixed.

**Stage 2.**
- Accepted on the first offer.
- One attempt moved the import onto derived state.
- The auditor's screen notes were fixed: fleet hidden when unreachable, empty state, singular "1 day".

**Stage 3.**
- Rejected aa61f7b:
  - days ≥ 2^31 caused a 500;
  - the rule-4 search hit its deadline on trap data.
- Rejected 14ac806:
  - `GET /summary?as_of` returned 500 before any advisory existed;
  - the rule-4 net was reached on planted constraint instances.
- These led to:
  - a conflict-learning completion search;
  - a cheap first pass over every deployment;
  - the as_of fix;
  - dashboard fixes.

**Stage 4.**
- Rejected 4be71fa and 4ee6748, both on rule-4 completion on planted instances (KL1).
- Those reviews led to:
  - replacing the Python searches with a compiled SAT search (Glucose 4 with restarts);
  - an NP-completeness argument (DECISIONS D4.8);
  - reset releasing memory (one out-of-memory kill seen before the fix);
  - a RUN.md test command that works without numpy.
- Screen fixes:
  - an amended-day badge;
  - the withdrawn count;
  - the closing action on each Act-first item;
  - plain error words;
  - phone order.

## Assumptions (where the text is silent; never a rejection ground)

- **Stage 1:**
  - R1: the token forms of feed and scanner;
  - R2, R6, R10, R16 (plan/rulings-1.md).
- **Stage 2:** Q10, the refresh token.
- **Stage 3:**
  - P6: after importing a stage-1 export, the as_of floor is the highest day in the document;
  - P10: the tie-break of the starting policy, used for measurement only.
- **Stage 4:**
  - S5: after importing a stage-1 or stage-2 export, the same floor applies to scans and `known`;
  - S6: `withdrawn` is reported first among several state refusals;
  - S10: a late scan naming a release dated after the scan's day is accepted.
- Corrected rulings:
  - P8: unknown keys inside a requirement → 422;
  - S13: an unknown advisory id in the path → 404 before the body is checked.

## What remains unproven

**KL1, a known limit in stages 3 and 4.**
- The rule: the rule-4 completion ("fewer than `slots` slots only when no set of upgrades of one deployment … would close an open exposure").
- On planted constraint instances (one deployment, 30 packages, 50–100 versions, 3–6 requires per release), the plan can stop at the 0.7 s net with 0 upgrades.
- On 38548c4 this happens in 4–8 of 24 grid cases, varying by process and load.
- Command: `python audit/tools/csp4.py http://127.0.0.1:<port> 5 30 90 25 50 4`.
- Rule 3 holds and every answer comes inside 1 s.
- It was never seen on full-size random data or in any simulator quarter.
- The builder's NP-completeness argument is in DECISIONS D4.8. The judges reviewed it but did not formally verify it.

**Speed notes** (inside the limits, over half of them):
- reads behind a plan at the net: up to 0.79 s;
- known reads over a late-scan state: up to 0.75 s;
- export at maximum history: 0.85–1.24 s, under other seats' load only;
- import: 5–6 s.

**Decision quality in stage 4.**
- No improvement attempt was committed: the stage time went to KL1.
- The worst quarters are the standard and interrupted profiles. There the main loss is slot shortage (79%), and the overdue ×5 weight makes it worse.
- The failed-upgrade scenario scores 130, the best a policy can do without knowing ahead that the upgrade will fail (50 with hindsight).

**Screen suggestions not done** (time):
- on the phone, Act first directly under the figures;
- a switch to hide accepted exposures;
- naming the withdrawn advisories behind the count.

**Carried design notes:** one global lock; the log only grows.

**The shipped checks are "a portion of the full tests".** The full judging suite has not been run here.

Tester suites (sealed, digests equal to seals) and quality tooling are in acceptance/ (commit 257e7df).
