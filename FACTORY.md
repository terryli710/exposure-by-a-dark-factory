# FACTORY

This factory is four coding-agent seats in one Band room, plus a clock that has no model. A person sends one message. The seats build the job stage by stage, judge each other's work, and accept or reject exact commits.

The idea it rests on: **no stage is accepted on one check.** A suite sealed before the code, an independent reading of every obligation by a seat on another model (with a browser walkthrough wherever there is a screen), and the event's check on a clean clone must all pass on the same commit hash. `README.md` shows the table for the submitted run.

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

Every run we started under these rules, including one we did not submit, is under "What failed".

## Seats

| Seat | Runs on | Owns | Does not |
|---|---|---|---|
| `lead` | Claude Code, `claude-opus-5-5`, medium | handoffs, rulings, acceptance, final report (`plan/`, `accepted/`) | write product code or tests |
| `builder` | Claude Code, `claude-opus-5-5`, high | the service of each stage with its tests, `Dockerfile` and `RUN.md` (`stage-<n>/`) | accept its own work, open another seat's tests |
| `tester` | Claude Code, `claude-opus-5-5`, high | the sealed acceptance suite, planted faults, speed, decision quality (`acceptance/`) | edit product code |
| `auditor` | Claude Code, `claude-sonnet-5-5`, high | the list of obligations, its own checks, the browser walkthrough (`audit/`) | edit product code, read the tester's verdict before its own checks are done |
| `timekeeper` | a script, no model (`factory/bin/timekeeper`) | one line to `lead` when the room has been silent for 40 minutes | decide anything, write to the repository, write to anyone else |

`mandates/` holds the text each Claude seat received: its own mandate followed by the rules all seats share (`factory/mandates/` and `factory/protocol.md`). The clock's mandate describes what its script does.

## One stage

1. Once both judges have accepted the previous stage and `accept-check` has passed, `lead` opens the next specification and sends the complete task and the complete specification to `tester` and `auditor`. Every stage opening carried the specification verbatim.
2. `auditor` commits a numbered list: each obligation, how someone outside could see that it holds, and whether the sentence can be read two ways. `tester` writes its suite from the specification. The two judges compare their lists directly.
3. `lead` rules on each unclear sentence in writing and cites the sentence it relies on.
4. `tester` maps the obligations to its tests and seals the suite: one commit with a SHA-256 over the files. Later amendments get a new digest and say whether code had been seen.
5. `builder` gets the task, the specification, the rulings and the plan. It copies the previous accepted folder, commits the copy alone, extends it, and offers one full commit hash. In every stage the first product commit came after the seal.
6. `tester` and `auditor` judge that commit at the same time, each from its own fresh copy, and commit a verdict file whose first line says ACCEPT or REJECT.
7. The first rejection goes to `builder` at once, with the reproduction and the sentence it breaks; the other judge sends what it has found so far and waits for the next revision. `builder` answers with one revision and a regression test for each finding.
8. Where the job scores decisions, `tester` measures each attempt on a fixed set of quarters `builder` has not used.
9. `lead` runs the event's check on a clean clone, then `accept-check`, and commits `accepted/stage-<n>.txt`. The folder is then frozen.

`accept-check` refuses a stage when any of these holds:

- no committed seal, or the first seal is not an ancestor of the first product commit (an exact copy of the previous stage does not count as product);
- a verdict file named after this exact commit is missing, or its first line does not say ACCEPT;
- a ticked obligation names no commit as evidence, or an obligation is not ticked;
- the event check's report names another commit, was not isolated, did not complete, overshoots, or does not claim this stage;
- the tree of this folder differs from the judged commit's, or the tree of an earlier accepted folder differs from its accepted commit's.

## Measured

Per stage, on `lead`'s stage clock:

| Stage | Opened | First seal | First product code | Accepted | Minutes | Rejected | Obligations with evidence | Tests at acceptance | Decision measure, mean / worst |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 21:07 | 21:28 | 21:36 | 22:38 | 91 | 1 | 127 of 127 | 461 | 49.8 / 16.3 |
| 2 | 22:39 | 23:06 | 23:14 | 00:11 | 92 | 0 | 116 of 116 | 580 | 51.9 / 20.7 |
| 3 | 00:12 | 00:26 | 00:39 | 03:07 | 175 | 2 | 118 of 118 | 702 | 70.0 / 42.1 |
| 4 | 03:09 | 03:26 | 03:43 | 06:38 | 209 | 2 | 100 of 100 | 871 | 66.3 / 46.2 |

The decision measure is ours, with the event's simulator on quarters the code never saw: 0 is the specification's starting policy, 100 is no loss. In every measured quarter the accepted version did better than the starting policy.

Per seat:

| Seat | Tool calls (share) | Messages | Commits | Tokens | At list prices |
|---|---|---|---|---|---|
| `lead` | 261 (8%) | 66 | 42 | 25.0 M | $10.89 |
| `builder` | 1,327 (41%) | 21 | 40 | 128.5 M | $64.42 |
| `tester` | 1,017 (32%) | 40 | 24 | 96.9 M | $51.67 |
| `auditor` | 619 (19%) | 27 | 31 | 54.5 M | $16.20 |
| All | 3,224 | 154 | 137 | 305.0 M | **$143.18** |

Prices are the event's own table in `harness/usage.py`. Applied to `usage.json` they give $143.18, which is how the judges read it; `evidence/usage-by-seat.txt` splits the same tokens by seat session. The seats ran on a subscription, so this is what the tokens would have cost, not a bill. Most of the tokens are cached input read again.

Teamwork, read from the room and the history:

- Every pair of seats addressed each other by handle in both directions: `lead`-`tester` 35/29, `lead`-`builder` 33/21, `lead`-`auditor` 32/23, `auditor`-`tester` 14/5, `tester`-`builder` 6/2, `auditor`-`builder` 3/2.
- The two judges wrote to each other 19 times: to compare their lists, reconcile findings and agree on known limits.
- All 40 commits under `stage-<n>/` are by `builder`; each short hash appears in the room. No commit by a person touches a stage folder.
- Four rejections were followed by fix commits from `builder`, the first of them 5 to 63 minutes later, judged again in the next round. After the fifth, a second rejection on the same rule with data built against the code, `lead` recorded the rule as a known limit and the next revision was accepted.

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

- **A file read too early.** At 21:08, three minutes after the message and before any code, `tester` printed the event's word list, which lies beside the specifications and holds names from all four stages. No specification of a later stage and no check source was opened. The dispatch barred the guide and the check sources but not that file. We state it rather than hide it.
- **The final report stayed in the repository.** It is committed as `plan/final-report.md`, but `lead` did not send it to the room as a message.

In a later run we did not submit (`official-b`, 18 December, with a fifth seat): at 18:25 the model service refused a turn of `builder` ("safeguards flagged this message") mid-turn, after a plain `git` command. Every later turn of that seat was refused too, because each turn sends the whole conversation again. Stages 1 and 2 had been accepted; stage 3 waited, the clock rang three times as designed, and the run stopped there. Nobody intervened.

What we changed after the submitted run is in `evidence/design-log-later.md`; that code is not in this repository's `factory/`, which holds the scripts and settings exactly as they ran (one name in its design log is replaced by "the operator"). In short: later specifications, the word list and the guide are packed away before a run and released one stage at a time; the final report goes to the room as a message; `timekeeper` restarts a seat whose turn the service refused, which gives it a new conversation, and passes on the last request it received (tested in a separate room only); `lead` names earlier specifications by path instead of pasting them again.

Before the submitted run, in rehearsals (`factory/docs/design-log.md`):

- Product code before the seal: in rehearsal 1, 9, 5 and 4 minutes before it. Since then `builder` starts after the seal, and `accept-check` refuses the other order.
- Speed on generated data: `builder` measured plans under half a second; `auditor` built data the specification allows and one plan took 35 seconds against a limit of 1.
- A message that waited: Band delivers a staged reply only when the turn ends, and `builder` kept working for 24 more minutes. An offer, a seal or a verdict now ends the turn, and the clock exists for a room that falls silent anyway.
- Lists never compared: in rehearsal 1 nobody compared the auditor's obligations with the tester's tests. The judges now compare them directly.
- A bound we asked for ourselves made answers incomplete; the mandate now asks for less work first.
- A seat from a second model vendor: the account had no quota left before the deadline.

## Limitations

- All four seats are Claude models in one harness. Two models from one vendor can share a blind spot; `auditor` on a different model is only a partial answer.
- We have not seen the judges' full checks.
- One known limit stands in stages 3 and 4: a planning rule (stage 3, rule 4) can be broken on constraint instances built against the code.
- The decision measure is ours; the judges use other quarters, and one revision varies widely across quarters (stage 3: 56.3 to 83.7 between profiles).
- `accept-check` reads records. It cannot tell whether a test is good or a verdict careful.
- In the submitted run the rules about when a file may be opened were instructions, not locks.
- Containers can reach the network while a seat works. The event's isolated check runs without it.

## Set it up

We have used it on one Mac with Apple silicon: Band 0.6.3, Claude Code 2.1.318, Colima 0.10.3, Python 3.12, Git.

1. **Install** Band Desktop with its `band` command, signed in (`band whoami` prints your handle and user id), and Claude Code at `~/.local/bin/claude`, signed in with a subscription that can run `claude-opus-5-5` and `claude-sonnet-5-5`.
2. **Folders.** Put this repository's `factory/` at `~/Developer/dark-factory/factory`; finished runs go to `~/Developer/dark-factory/runs`. The workspace the seats may write in is named in `factory/settings/workspace.txt` (ours: `/Users/Shared/dark-factory/workspace`). Clone the event's kit into it as `starfield-buildathon-2026` and prepare it as its guide says, with `.venv`.
3. **Docker that sees only the workspace.** `colima start --profile darkfactory`, with the workspace as the only mount (in `~/.colima/darkfactory/colima.yaml`: `mounts: - location: /Users/Shared/dark-factory/workspace, writable: true`). Then link its socket beside the workspace, where the seats look for it: `ln -s ~/.colima/darkfactory/docker.sock /Users/Shared/dark-factory/docker.sock`. Run one isolated check from the kit on any repository with a `stage-1/` to build the image `df-harness-runner`.
4. **Open a run:** `factory/bin/new-run practice-1 toy`. It archives the previous run, creates the four Claude seats from `factory/mandates/` and the clock's identity, makes an empty result repository and opens a room with everyone in it. If the previous run's name starts with `official`, it refuses until that run's room is downloaded from the Band console as `<workspace>/run/result/room.json`, because the next step deletes the seats.
5. **Read the message, then send it once:** `factory/bin/dispatch`, then `factory/bin/dispatch --send`. It records the dispatch time and starts the clock; check that `run/run.json` now has `dispatched`.
6. **Leave the room alone.** `factory/bin/watch-run` only reads; it returns on an acceptance, an error, a permission request or 15 quiet minutes, so run it again until the final report is committed.
7. **Read the result:** `factory/bin/save-room <workspace>/run`, `factory/bin/run-report <workspace>/run`, `factory/bin/room-lint <workspace>/run` (needs the kit), `python3 factory/bin/seat-usage`.

Start with the event's practice job. Our first practice run with an earlier version of these mandates ended with four accepted stages in 99 minutes.

## Point it at another problem

For a job in the kit's format, no mandate changes: the kit's `challenges/<job>/spec/stage-<n>.md` files, then `new-run <name> <job>`. Facts the specifications do not give go in `factory/settings/notes-<job>.md`. The mandates name roles and never a job: they hold none of the 62 words of the event's track vocabulary (`evidence/vocabulary.txt`).

For a job outside the kit, change the check command in `factory/settings/dispatch.md`, the fields `accept-check` reads from the check's report, the kit paths in `dispatch` and `room-lint`, and the four stages that `run-report` and `room-lint` assume.

## Safety

The seats run unattended, so the limits are in the sandbox, not only in words (`factory/settings/seat-claude.json`): writing only in the workspace and the temporary folder; SSH, cloud, Band, Claude and Codex settings, the keychain and personal notes unreadable; no web search; shell commands reach only the Python and npm registries; only the factory's own settings and hook are loaded, no operator memory or skills; each seat commits under its own name, and the shared rules forbid amending, rebasing and force.

## What we reused

Band Desktop, Claude Code and the event's kit. Two ideas come from Lights Out by Zeyu Sun: a clock without a model that writes to the lead when the room is silent, and a program that refuses a stage whose records are incomplete. We wrote our own scripts for both.
