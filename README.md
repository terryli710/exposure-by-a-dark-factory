# Exposure by a dark factory

Team Teal Workflow, track `exposure`.

Exposure tells an operations team which of its deployments run vulnerable software and which upgrades to make today. Four coding agents in one Band room built it from one human message.

**Video:** <https://youtu.be/yfv1yISd3wk> (3:46)

- **Result:** all four stages accepted. A clean clone of the final commit, checked with `harness run --all --mode isolated`, claims every stage with a share of 1.0.
- **Human input:** one message, at 21:05 PT on 16 December 2026. Nobody wrote in the room after it.
- **Time:** the last stage was accepted at 06:38 the next morning. The last seat message came at 06:51, 586 minutes after the first.
- **Cost:** $143.18 at list prices, for 305 million tokens. The seats ran on a subscription, so this figure is not a bill.
- **Bad work caught:** five revisions were rejected. Every one of them had passed the event's own check.
- **Limits:** all four seats are Claude models, and one planning rule can still be broken on data built against the code. `FACTORY.md` lists the rest.

## How a stage is accepted

![One stage: the lead opens it, the tester and the auditor read the specification separately, the tester seals its tests, the builder offers one commit, both judge it, a rejection goes back to the builder, and after two accepts the lead runs the event's check and freezes the stage](evidence/screens/flow.svg)

A stage was accepted only after two independent judges had passed the same commit, and the event's check had claimed that same commit on a clean clone. A clock without a model writes to the lead if the room falls silent. It never needed to.

## Two judges and the event's check, on one commit

| Stage | Accepted commit | `tester`: sealed acceptance suite | `auditor`: every obligation, and the screen in a browser | The event's check |
|---|---|---|---|---|
| 1 | `c7e3534` | first sealed 21:28, first product code 21:36; 461 tests at acceptance; ACCEPT on `c7e3534` | 127 of 127 obligations with evidence; ACCEPT on `c7e3534`. No screen in stage 1 | `lead` on a clean clone of `c7e3534`, isolated: claims stage 1 |
| 2 | `05f0c74` | first sealed 23:06, first code 23:14; 580 tests; ACCEPT | 116 of 116; every screen state at 375 and 1280 px; ACCEPT | claims stage 2 |
| 3 | `c609a23` | first sealed 00:26, first code 00:39; 702 tests; ACCEPT | 118 of 118, one known limit; every screen state at both widths; ACCEPT | claims stage 3 |
| 4 | `38548c4` | first sealed 03:26, first code 03:43; 871 tests; ACCEPT | 100 of 100, the same known limit; every screen state at both widths; ACCEPT | claims stage 4 |

All four stage folders are unchanged from their accepted commit to the final commit, and the clean-clone check of the final commit claims all four.

- **`tester`** writes its suite from the specification, the rulings and the auditor's list. It commits a SHA-256 digest of the suite before the first product code of the stage. In every stage the first seal commit precedes the first product commit. The suite may be amended after code exists. Each amendment has a new digest and a note stating whether code had been seen. There were 2 to 4 amendments per stage.
- **`auditor`** runs on a different model (`claude-sonnet-5-5`) from `tester` (`claude-opus-5-5`). It lists every obligation in the specification and describes how an external observer could verify that each obligation holds. It ticks each obligation and records the commit on which it observed that the obligation held. When a stage has a screen, it starts the service using `RUN.md`, uses the dashboard in Chromium at phone and desktop widths to visit every state named in the specification, and opens each screenshot.
- **The event's check** runs on a clean clone of the exact commit. `lead` runs it before acceptance.
- `evidence/tools/same-commit` produces the table. It checks that the name and first line of each verdict file identify the accepted commit and say ACCEPT. It checks that the first seal precedes the first product commit and that every obligation is ticked. It checks that `lead`'s check report identifies the commit and claims the stage in isolated mode. It also checks that the auditor's verdict on that commit points to its screenshots and that the stage folder has not changed since that commit. If any check fails, it exits 1.

## Every rejection

This table includes every rejection. Every revision in the table passed the event's check.

| Stage | Rejected revision | By | What was wrong | Fix |
|---|---|---|---|---|
| 1 | `fedf8af` | `tester` and `auditor` | the Authorization scheme was matched case-insensitively and with extra spaces | `c33493f`, 5 min later |
| 3 | `aa61f7b` | `tester` | a day number of 2^31 or more caused a server error; the rule-4 search ran out of time on hard data | `7cefac5` (days), `5a71948` (an exact search for rule 4) |
| 3 | `14ac806` | `auditor` | reading the summary of an earlier day failed before any advisory existed; the rule-4 search still gave up on planted instances | `7b57413` (summary), `bb2b186` (a conflict-learning search) |
| 4 | `4be71fa` | `auditor` | rule 4 incomplete on planted constraint instances | `62c52d8`: a compiled SAT search |
| 4 | `4ee6748` | `auditor` | rule 4 still failed on some of the same planted instances | after two rejections on data built against the code, `lead` recorded the rule as a known limit; `38548c4` was then accepted by both |

`evidence/rejections.md` lists each verdict file, the room message that carried it, and where the event's check on that revision is recorded.

## See it

| Desktop | Phone |
|---|---|
| ![Dashboard at desktop width](evidence/screens/desktop.png) | ![Dashboard at phone width](evidence/screens/phone.png) |

Docker and Python 3 are required. Run the following from the repository root.

```sh
docker build -t exposure-s4 stage-4
docker run -d --name exposure-s4 --cpus 2 --memory 3g -e PORT=8080 -p 8080:8080 exposure-s4
until curl -sf localhost:8080/health >/dev/null; do sleep 1; done
python3 stage-4/seed_example.py http://localhost:8080
open http://localhost:8080/dashboard
```

Type the operations token `ops-demo` and choose Open. The example shows a fleet of 12 deployments in 4 teams on day 40. It includes amended, withdrawn and exploited advisories, a late scan and two accepted risks. See `stage-4/RUN.md` for the remaining instructions, including how to remove the container.

## What it does

Security advisories arrive every day, but each deployment can only be changed on certain days (its change slots). The service records what every deployment reported in its latest scan, matches those results against the advisories, and sets a day by which each problem must be fixed. Once a day it answers which upgrades to make with the change slots available.

It doesn't scan machines or install anything. A scanner and an advisory feed report to it, and teams carry out its plans.

We measured its decisions using the event's simulator on quarters the code had never seen. On this scale, 0 represents the specification's starting policy and 100 represents no loss. The mean score for stage 1 was 49.8. The means for stage 2, stage 3 and stage 4 were 51.9, 70.0 and 66.3, respectively. In every measured quarter, the accepted version performed better than the starting policy. The judges play other quarters.

Stages 3 and 4 record a known limit. One planning rule (stage 3, rule 4) can be violated on constraint instances constructed against the code. The judges' full-size random data and the simulator's quarters satisfied the rule. See `accepted/stage-4.txt` for details.

## How to read this repository

Start with `FACTORY.md`. It describes the seats, the cost of the run, what failed, and how to set up the factory.

| Path | What it holds | Written by |
|---|---|---|
| `stage-1/` to `stage-4/` | one complete service per stage, each with `Dockerfile` and `RUN.md` | `builder` |
| `plan/` | the task, rulings, plans, the final report | `lead` |
| `accepted/` | one record per accepted stage: the commit and all the evidence | `lead` |
| `acceptance/` | per stage the seal and its amendments, the verdicts, the decision measurements | `tester` |
| `audit/` | per stage every obligation with its evidence, the verdicts, the screenshots | `auditor` |
| `mandates/` | the instructions each Claude seat received, and the clock's mandate | team |
| `factory/` | the scripts and seat settings that ran this, as they were at the dispatch | team |
| `evidence/` | outputs of the programs behind the numbers here, and those programs | team, after the run |
| `room.json` | the Band room of this run, downloaded whole and unchanged | Band |
| `usage.json` | tokens per model, from the event's `harness usage` | event's tool |

All 40 commits under the stage folders are by `builder`. Each of their short hashes appears in the room. Of these, 34 appear in the seats' messages and the rest appear in tool output. No commit by a person touches a stage folder.

Prepare the event's kit at `$KIT` as directed by its guide. Run the following from a clone to reproduce the numbers.

```sh
python3 factory/bin/run-report .
python3 evidence/tools/same-commit . evidence/checks evidence/check-all
cd "$KIT" && .venv/bin/python -m harness run --track exposure --repo "$OLDPWD" --all --mode isolated --out check-again
```

## Credit

Two ideas come from Lights Out by Zeyu Sun. One is a clock without a model that writes to the lead when the room is silent. The other is a program that refuses a stage whose records are incomplete. We wrote our own scripts for both. We also used Band Desktop, Claude Code and the event's kit.

Licence: MIT, in `LICENSE`.
