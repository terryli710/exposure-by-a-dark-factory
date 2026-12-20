# Exposure by a dark factory

Team Teal Workflow, track `exposure`.

Exposure tells an operations team which of its deployments run vulnerable software and which upgrades to make today. Four coding agents in one Band room built it from one human message, in four stages. No stage was accepted until two independent judges had passed the same commit and the event's check had claimed it on a clean clone.

**This run.** One human message at 21:05 PT on 16 December 2026. All four stages accepted by 06:38 the next morning; 586 minutes from the first to the last seat message. Accepted commits `c7e3534`, `05f0c74`, `c609a23`, `38548c4`. Five revisions were rejected before them, and the event's own check had passed every one of the five. A clean clone of the final commit, checked with `harness run --all --mode isolated`, claims every stage, share 1.0. Spend: $143.18 at list prices for 305 million tokens; the seats ran on a subscription, so this is not a bill. The clock never had to ring. Nobody wrote in the room after the first message.

## Two judges and the event's check, on one commit

| Stage | Accepted commit | `tester`: sealed acceptance suite | `auditor`: every obligation, and the screen in a browser | The event's check |
|---|---|---|---|---|
| 1 | `c7e3534` | first sealed 21:28, first product code 21:36; 461 tests at acceptance; ACCEPT on `c7e3534` | 127 of 127 obligations with evidence; ACCEPT on `c7e3534`. No screen in stage 1 | `lead` on a clean clone of `c7e3534`, isolated: claims stage 1 |
| 2 | `05f0c74` | first sealed 23:06, first code 23:14; 580 tests; ACCEPT | 116 of 116; every screen state at 375 and 1280 px; ACCEPT | claims stage 2 |
| 3 | `c609a23` | first sealed 00:26, first code 00:39; 702 tests; ACCEPT | 118 of 118, one known limit; every screen state at both widths; ACCEPT | claims stage 3 |
| 4 | `38548c4` | first sealed 03:26, first code 03:43; 871 tests; ACCEPT | 100 of 100, the same known limit; every screen state at both widths; ACCEPT | claims stage 4 |

All four stage folders are unchanged from their accepted commit to the final commit, and the clean-clone check of the final commit claims all four.

- **`tester`** writes its suite from the specification, the rulings and the auditor's list, and commits a SHA-256 digest of it before the first product code of the stage. In every stage the first seal commit is older than the first product commit. A suite may be amended after code exists; each amendment is a new digest with a note saying whether code had been seen (2 to 4 amendments per stage).
- **`auditor`** runs on a different model (`claude-sonnet-5-5`) from `tester` (`claude-opus-5-5`). It lists every obligation in the specification, how someone outside could see that it holds, and ticks each one with the commit it was seen on. Where a stage has a screen, it starts the service from `RUN.md`, drives the dashboard in Chromium at phone and desktop width through every state the specification names, and opens each screenshot.
- **The event's check** is run by `lead` on a clean clone of the exact commit before acceptance.
- `evidence/tools/same-commit` produces the table. It checks that each verdict file's name and first line name the accepted commit and say ACCEPT, that the first seal is older than the first product commit, that every obligation is ticked, that `lead`'s check report names the commit and claims the stage in isolated mode, that the auditor's verdict on the commit points to its screenshots, and that the stage folder has not changed since. It exits 1 otherwise.

## Every rejection

No rejection is picked out: these are all of them. The event's check passed on every revision in this table.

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

You need Docker and Python 3. From the repository root:

```sh
docker build -t exposure-s4 stage-4
docker run -d --name exposure-s4 --cpus 2 --memory 3g -e PORT=8080 -p 8080:8080 exposure-s4
until curl -sf localhost:8080/health >/dev/null; do sleep 1; done
python3 stage-4/seed_example.py http://localhost:8080
open http://localhost:8080/dashboard
```

Type the operations token `ops-demo` and choose Open. The example is a fleet of 12 deployments in 4 teams on day 40, with amended, withdrawn and exploited advisories, a late scan and two accepted risks. `stage-4/RUN.md` has the rest, including how to remove the container.

## What it does

Advisories arrive every day, and each deployment can be changed only on certain days. The service records what every deployment reported in its latest scan, matches it against the advisories, sets a day by which each problem must be fixed, and answers once a day which upgrades to make with the slots available. It does not scan machines or install anything: a scanner and a feed report to it, and teams carry out its plans.

Our own measure of its decisions, with the event's simulator on quarters the code never saw (0 is the specification's starting policy, 100 is no loss): stage 1 mean 49.8, stage 2 51.9, stage 3 70.0, stage 4 66.3. In every measured quarter the accepted version did better than the starting policy. The judges play other quarters.

Known limit, recorded in stages 3 and 4: one planning rule (stage 3, rule 4) can be broken on constraint instances built against the code. The judges' full-size random data and the simulator's quarters met it. Details in `accepted/stage-4.txt`.

## How to read this repository

Start with `FACTORY.md`: the seats, what the run cost, what failed, and how to stand the factory up.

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

All 40 commits under the stage folders are by `builder`. Each of their short hashes appears in the room: 34 in the seats' messages, the rest in tool output. No commit by a person touches a stage folder.

To get the numbers again from a clone (the event's kit prepared as its guide says, at `$KIT`):

```sh
python3 factory/bin/run-report .
python3 evidence/tools/same-commit . evidence/checks evidence/check-all
cd "$KIT" && .venv/bin/python -m harness run --track exposure --repo "$OLDPWD" --all --mode isolated --out check-again
```

## Credit

Two ideas come from Lights Out by Zeyu Sun: a clock without a model that writes to the lead when the room is silent, and a program that refuses a stage whose records are incomplete. We wrote our own scripts for both. We also used Band Desktop, Claude Code and the event's kit.

Video: {{VIDEO_URL}}. Licence: MIT, in `LICENSE`.
