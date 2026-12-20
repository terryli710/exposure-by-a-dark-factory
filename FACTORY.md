# FACTORY

The factory is four coding-agent seats in one Band room, plus a clock with no AI model behind it. A person sends one message describing the job; the seats build it stage by stage, judge each other's work, and accept or reject exact commits.

The idea it rests on: **no stage is accepted on one check.** Three checks must pass on the same commit hash. First, a test suite sealed before any product code exists. Second, an independent reading of every obligation by a seat on another model, with a browser walkthrough wherever there is a screen. Third, the event's check on a clean clone of that commit. `README.md` shows the table for the submitted run.

## The submitted run

| | |
|---|---|
| Run | `official-a`, dispatched 16 December 2026 21:05 PT, factory commit `55ff5e3` of our factory repository, which is the `factory/` folder here |
| Result | 4 of 4 stages accepted, the last at 06:38; 586 minutes from the first to the last seat message |
| Human messages | 1. Nobody wrote in the room afterwards |
| Clock rings | 0. Error events: 0. Longest silence after the dispatch: 11 minutes |
| Rejected revisions | 5, every one of which had passed the event's check |
| Clean clone of the final commit, `--all --mode isolated` | every stage claimed, share 1.0 |
| Spend | $143.18 at list prices, 305 million tokens |

The "What failed" section documents every run we started under these rules, including one we did not submit.

## Seats

| Seat | Runs on | Owns | Does not |
|---|---|---|---|
| `lead` | Claude Code, `claude-opus-5-5`, medium | handoffs, rulings, acceptance, final report (`plan/`, `accepted/`) | write product code or tests |
| `builder` | Claude Code, `claude-opus-5-5`, high | the service of each stage with its tests, `Dockerfile` and `RUN.md` (`stage-<n>/`) | accept its own work, open another seat's tests |
| `tester` | Claude Code, `claude-opus-5-5`, high | the sealed acceptance suite, planted faults, speed, decision quality (`acceptance/`) | edit product code |
| `auditor` | Claude Code, `claude-sonnet-5-5`, high | the list of obligations, its own checks, the browser walkthrough (`audit/`) | edit product code, read the tester's verdict before its own checks are done |
| `timekeeper` | a script, no model (`factory/bin/timekeeper`) | one line to `lead` when the room has been silent for 40 minutes | decide anything, write to the repository, write to anyone else |

`mandates/` contains the text each Claude seat received. Each seat received its own mandate followed by the rules common to all seats (`factory/mandates/` and `factory/protocol.md`). The clock's mandate describes what its script does.

## One stage

1. After both judges accept the previous stage and `accept-check` passes, `lead` opens the next specification and sends the complete task and specification to `tester` and `auditor`. The message opening each stage included the specification verbatim.
2. `auditor` commits a numbered list that identifies each obligation, explains how an outside observer could verify that it holds, and records whether the sentence can be read two ways. `tester` writes its suite from the specification. The two judges compare their lists directly.
3. `lead` rules on each unclear sentence in writing and cites the sentence it relies on.
4. `tester` maps the obligations to its tests and seals the suite in one commit with a SHA-256 digest of the files. Each later amendment includes a new digest and states whether the code had been seen.
5. `builder` receives the task, the specification, the rulings and the plan. It copies the previous accepted folder, commits the copy by itself, extends it, and submits one full commit hash. In every stage the first product commit came after the seal.
6. `tester` and `auditor` judge the commit concurrently, each using its own fresh copy. Each commits a verdict file with ACCEPT or REJECT on the first line.
7. The judge who first issues a rejection sends it to `builder` immediately, together with the reproduction and the sentence the commit violates. The other judge sends its findings so far and waits for the next revision. `builder` responds with one revision and a regression test for each finding.
8. Where the job scores decisions, `tester` measures each attempt on a fixed set of quarters `builder` has not used.
9. `lead` runs the event's check on a clean clone, then `accept-check`, and commits `accepted/stage-<n>.txt`. The folder is then frozen.

`accept-check` refuses a stage if any of the following conditions apply:

- there is no committed seal, or the first seal is not an ancestor of the first product commit (an exact copy of the previous stage does not count as product);
- a verdict file named after this exact commit is missing, or its first line does not say ACCEPT;
- a ticked obligation cites no commit as evidence, or an obligation is not ticked;
- the report from the event's check names a different commit or does not claim this stage, or the event's check ran without isolation, did not complete, or exceeded a limit;
- the folder's tree differs from the tree of the judged commit, or the tree of an earlier accepted folder differs from the tree of its accepted commit.

## Measured

Per stage, on `lead`'s stage clock:

| Stage | Opened | First seal | First product code | Accepted | Minutes | Rejected | Obligations with evidence | Tests at acceptance | Decision measure, mean / worst |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 21:07 | 21:28 | 21:36 | 22:38 | 91 | 1 | 127 of 127 | 461 | 49.8 / 16.3 |
| 2 | 22:39 | 23:06 | 23:14 | 00:11 | 92 | 0 | 116 of 116 | 580 | 51.9 / 20.7 |
| 3 | 00:12 | 00:26 | 00:39 | 03:07 | 175 | 2 | 118 of 118 | 702 | 70.0 / 42.1 |
| 4 | 03:09 | 03:26 | 03:43 | 06:38 | 209 | 2 | 100 of 100 | 871 | 66.3 / 46.2 |

We defined the decision measure and used the event's simulator to evaluate quarters the code had never seen. A score of 0 represents the specification's starting policy, and 100 represents no loss. In every measured quarter the accepted version did better than the starting policy.

Per seat:

| Seat | Tool calls (share) | Messages | Commits | Tokens | At list prices |
|---|---|---|---|---|---|
| `lead` | 261 (8%) | 66 | 42 | 25.0 M | $10.89 |
| `builder` | 1,327 (41%) | 21 | 40 | 128.5 M | $64.42 |
| `tester` | 1,017 (32%) | 40 | 24 | 96.9 M | $51.67 |
| `auditor` | 619 (19%) | 27 | 31 | 54.5 M | $16.20 |
| All | 3,224 | 154 | 137 | 305.0 M | **$143.18** |

We used the event's prices in `harness/usage.py`. Applying those prices to `usage.json` gives $143.18, which is how the judges price it. The file `evidence/usage-by-seat.txt` breaks down the same tokens by seat session. The seats ran on a subscription, so the amount represents what the tokens would have cost, not a bill. Most of the tokens come from rereading cached input.

The room and the commit history document how the seats worked together:

- Every pair of seats addressed each other by handle in both directions: `lead`-`tester` 35/29, `lead`-`builder` 33/21, `lead`-`auditor` 32/23, `auditor`-`tester` 14/5, `tester`-`builder` 6/2, `auditor`-`builder` 3/2.
- The two judges wrote to each other 19 times to compare their lists, reconcile findings and agree on known limits.
- `builder` made all 40 commits under `stage-<n>/`. Each short hash appears in the room. No commit by a person modifies a stage folder.
- After each of four rejections, `builder` made fix commits. Across those rejections, the first fix commit followed the rejection by 5 to 63 minutes. The judges reviewed the fixes in the next round. The fifth rejection was the second on the same rule and used data built against the code. After that rejection, `lead` recorded the rule as a known limit, and the next revision was accepted.

## Design choices and what each one cost

| Choice | Why | What it cost in the submitted run |
|---|---|---|
| Two judges who read the text separately, on different models | One misses what the other finds. Every one of the five rejected revisions had passed the event's check | The two judges' whole work, including speed, simulator and browser checks: 47% of the spend ($67.87 of $143.18) and 51% of the tool calls |
| The suite is sealed before product code | The history then shows the tests did not follow the code | The first seal came 21, 27, 14 and 17 minutes after each stage opened |
| A browser walkthrough of every state at two widths | People follow `RUN.md` by hand; a screen can pass every API test and still be broken | Part of `auditor`'s $16.20; 97 screenshots over three stages |
| A fix request goes out on the first rejection | A known defect should not wait for the second verdict | The second judge may stop on a revision that is already being replaced |
| A fixed time for each stage: 1 h 45, 1 h 45, 3 h 30, 4 h, then at most one repair round of 45 minutes for an open finding (the last stage repairs until accepted) | Later stages weigh more in the score | Stages took 91, 92, 175 and 209 minutes. In stages 3 and 4 no improvement attempt was committed after the first correct revision |
| A written rule for what rejects a revision | Without it the judges split on what is serious | A wrong answer that appears only with data built against the code stops a stage at most twice, then becomes a known limit. This happened once, in stage 4 |
| High effort for `builder` and `tester` | A failed check costs more than time | Not measured against a lower setting with the same mandates |
| Four new seats for every run | No session, room or memory carries over | No model cost |

## When something goes wrong

| Failure | What notices it | What happens |
|---|---|---|
| `builder` misreads a sentence | Two seats that read the same text | One fix request with the sentence and a command that reproduces it |
| The suite has a hole | `tester` plants faults in throwaway copies of the first revision that passes everything | It adds a test for any fault not caught. Stage 1: five of five caught in 21 seconds (`acceptance/verdicts/stage-1-9158280….md`) |
| The suite is changed to fit the code | Every amendment is a commit with a new digest and a note whether code had been seen | Anyone can see it in the history |
| The service is slow only on rare data | `builder` and `tester` measure the hardest data the limits permit, at full size, under the judges' processor and memory limits | A miss that repeats ten minutes later under recorded load rejects the revision |
| Five rejected revisions in one stage | `lead` counts | The best revision that passes the event's check is restored and accepted without `accept-check`, its findings recorded as the next stage's first work. Did not happen |
| A message was not delivered, or a seat is stuck | `timekeeper`, after 40 silent minutes, six lines at most | `lead` finds who owes the next step and asks again; a judge still silent at the second line is recorded as missing; a `builder` still silent at the third stops the line. The clock did not ring in the submitted run |
| A seat asks for a permission | A hook refuses it | The seat looks for another way. Nobody is asked |

## What failed

In the submitted run:

- **A file read too early.** At 21:08, three minutes after the message and before any code, `tester` printed the event's word list. The list is stored alongside the specifications and contains names from all four stages. No later-stage specification or check source was opened. The dispatch prohibited opening the guide and the check sources but did not prohibit opening the word list. We disclose the read explicitly.
- **The final report stayed in the repository.** The report is committed as `plan/final-report.md`. The `lead` seat did not send it to the room as a message.

In a later run that we did not submit (`official-b`, 18 December, with a fifth seat), the model service refused a turn of `builder` ("safeguards flagged this message") at 18:25, after a plain `git` command and before the turn ended. The service refused every later turn of that seat because each turn resends the entire conversation. Stages 1 and 2 had been accepted. Stage 3 waited, the clock rang three times as designed, and the run stopped at that stage. Nobody intervened.

The file `evidence/design-log-later.md` documents the changes we made after the submitted run. This repository's `factory/` excludes the later code and contains the scripts and settings exactly as they ran. Its design log replaces one name with "the operator". The later specifications, the word list and the guide are set aside before a run. They are released one stage at a time. The final report is sent to the room as a message. When the service refuses a seat's turn, `timekeeper` restarts the seat, giving it a new conversation, and passes on the last request the seat received. This restart and handoff were tested only in a separate room. The `lead` seat refers to earlier specifications by path instead of pasting them again.

Before the submitted run, in rehearsals (`factory/docs/design-log.md`):

- In rehearsal 1, product code appeared 9, 5 and 4 minutes before the seal. Since then, `builder` starts after the seal, and `accept-check` refuses a stage if product code precedes the seal.
- On generated data, `builder` measured plans at under half a second. The `auditor` seat generated data allowed by the specification, and one plan took 35 seconds against a limit of 1.
- Band delivers a staged reply only when the turn ends. The message was delayed because `builder` kept working for 24 more minutes. An offer, a seal or a verdict now ends the turn. The clock addresses cases in which the room still falls silent.
- In rehearsal 1, nobody compared the auditor's obligations with the tester's tests. The judges now compare them directly.
- A bound we requested made the answers incomplete. The mandate now requests less work first.
- The account for a seat from a second model vendor had no quota left before the deadline.

## Limitations

- All four seats are Claude models in one harness. Two models from one vendor can share a blind spot. Using a different model for `auditor` addresses this limitation only partially.
- We have not seen the judges' full checks.
- One known limit remains in stages 3 and 4. A planning rule (stage 3, rule 4) can be violated on constraint instances built against the code.
- We defined the decision measure. The judges use other quarters. The results for one revision vary widely across quarters (stage 3 results range from 56.3 to 83.7 between profiles).
- `accept-check` reads records. It cannot assess the quality of a test or the care with which a verdict was reached.
- In the submitted run, instructions specified when a file could be opened, and no locks enforced those rules.
- Containers can reach the network while a seat works. The event's isolated check runs without it.

## Set it up

We have used it on one Mac with Apple silicon and Band 0.6.3, Claude Code 2.1.318, Colima 0.10.3, Python 3.12 and Git.

1. **Install** Band Desktop with its `band` command and sign in. The command `band whoami` prints your handle and user id. Install Claude Code at `~/.local/bin/claude` and sign in with a subscription that can run `claude-opus-5-5` and `claude-sonnet-5-5`.
2. **Folders.** Put this repository's `factory/` at `~/Developer/dark-factory/factory`. Finished runs go to `~/Developer/dark-factory/runs`. The file `factory/settings/workspace.txt` specifies the workspace that the seats may write to. We use `/Users/Shared/dark-factory/workspace`. Clone the event's kit into the workspace as `starfield-buildathon-2026` and follow the kit's guide to prepare it with `.venv`.
3. **Docker that sees only the workspace.** Run `colima start --profile darkfactory` with the workspace as the only mount. In `~/.colima/darkfactory/colima.yaml`, use `mounts: - location: /Users/Shared/dark-factory/workspace, writable: true`. The seats look for the socket beside the workspace. Link it there with `ln -s ~/.colima/darkfactory/docker.sock /Users/Shared/dark-factory/docker.sock`. Run one isolated check from the kit on any repository with a `stage-1/` to build the image `df-harness-runner`.
4. **Open a run:** Run `factory/bin/new-run practice-1 toy`. It archives the previous run, creates the four Claude seats from `factory/mandates/`, creates the clock's identity, initializes an empty result repository and opens a room with everyone in it. If the previous run's name starts with `official`, the command refuses to proceed until that run's room is downloaded from the Band console as `<workspace>/run/result/room.json`, because the next step deletes the seats.
5. **Read the message, then send it once:** Run `factory/bin/dispatch`, then `factory/bin/dispatch --send`. Sending records the dispatch time and starts the clock. Verify that `run/run.json` now has `dispatched`.
6. **Leave the room alone.** The command `factory/bin/watch-run` only reads. It returns on an acceptance, an error, a permission request or 15 minutes of inactivity. Run it again until the final report is committed.
7. **Read the result:** Run `factory/bin/save-room <workspace>/run`, `factory/bin/run-report <workspace>/run`, `factory/bin/room-lint <workspace>/run` (requires the kit), and `python3 factory/bin/seat-usage`.

Start with the event's practice job. Our first practice run with an earlier version of these mandates ended with four accepted stages in 99 minutes.

## Point it at another problem

For a job in the kit's format, the mandates require no changes. Use the kit's `challenges/<job>/spec/stage-<n>.md` files, then run `new-run <name> <job>`. Put facts missing from the specifications in `factory/settings/notes-<job>.md`. The mandates name roles and never name a job. They contain none of the 62 words of the event's track vocabulary (`evidence/vocabulary.txt`).

For a job outside the kit, change the check command in `factory/settings/dispatch.md`, the fields `accept-check` reads from the check's report, the kit paths in `dispatch` and `room-lint`, and the four stages that `run-report` and `room-lint` assume.

## Safety

Because the seats run unattended, the sandbox enforces limits in addition to the written rules (`factory/settings/seat-claude.json`). Seats can write only in the workspace and the temporary folder. They cannot read SSH, cloud, Band, Claude or Codex settings, the keychain or personal notes. Web search is unavailable, and shell commands can reach only the Python and npm registries. Only the factory's own settings and hook are loaded. Operator memory and skills are excluded. Each seat commits under its own name, and the shared rules forbid amending, rebasing and force.

## What we reused

The project uses Band Desktop, Claude Code and the event's kit. Two ideas come from Lights Out by Zeyu Sun. One is a clock that uses no model and writes to the lead when the room is silent. The other is a program that refuses a stage whose records are incomplete. We wrote our own scripts for both.
