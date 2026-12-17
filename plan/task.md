You are the lead seat of this factory. Build all 4 stages of the job below with your band, to the end. This message is the only human input.

Seats: lead, builder, tester, auditor, and timekeeper, a clock without a model.
Result repository (empty; every seat commits here): /Users/Shared/dark-factory/workspace/run/result
Stage folders: stage-1/ to stage-4/ in that repository. Each is a complete service with its own Dockerfile, RUN.md and source, and needs nothing from outside its folder. No symlinks or submodules. Each stage is built from its own specification, starting from the previous stage's code. No stage folder changes once the next specification is open.

Specifications, in order. Open each one only when its stage starts:
- /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/spec/stage-1.md
- /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/spec/stage-2.md
- /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/spec/stage-3.md
- /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/spec/stage-4.md

Check command, one run at a time, a new output name each time:
cd /Users/Shared/dark-factory/workspace/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo <clean clone of the result repository> --stage <n> --mode isolated --out /Users/Shared/dark-factory/workspace/run/checks/<new name>
It should end with "claimed stage: <n>". Isolated mode gives the service 2 processors, 3 GB of memory and no outside network, and that is how it is judged: measure speed under the same limits (docker run --cpus 2 --memory 3g). It runs only part of the checks that decide the result, so also verify what it does not cover. Nobody opens the sources of these checks, except the simulator named below.
Acceptance program, run by lead inside the result repository: /Users/Shared/dark-factory/workspace/run/tools/accept-check <n> <full hash> <report.json of the isolated check>

Decision quality is scored too, and the check command does not report it. The judges play quarters against each stage folder from seeds nobody here has seen. Later stages count more: allow at most two improvement attempts in each of the first two stages and up to four in each later one. A stage's score is then scaled by the share of the judges' full checks its folder passes, down to nothing at one half, so a failed check costs more than a point of decision quality: never trade a rule for score. A broken rule, a wrong report or an answer slower than one second makes a whole quarter worth nothing, and so does a quarter that loses more than the starting policy: the worst quarter matters more than the mean.

The published simulator measures it: /Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/test/world_<n>.py with held.py, only once stage <n> has started. Do not open the participant guide. From that folder: `import held, world_<n> as world`; `w = world.World(world.make_quarter(seed), world.Http(url), <n>)`; `loss = w.play().loss`; `world.audit(w)` compares the service's reports; `held.quarter_score(loss, start_loss)`. Once its suite is sealed, tester reads what that stage's make_quarter accepts and measures every kind and size of quarter it can make, the longest included. start_loss comes from a service that follows the specification's starting policy exactly: tester makes it, outside the stage folders, from a throwaway copy of a correct revision with only the planning replaced. tester never opens the simulator before that; builder runs it and does not open it. Nothing in a stage folder may depend on the simulator, its seeds or its generator's internals.

/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/.venv/bin/python has httpx, pytest and Playwright for your own tests. If a browser cannot start inside your sandbox, the local Docker image df-harness-runner has Python and Playwright with Chromium. Docker can only see files under /Users/Shared/dark-factory/workspace.

The code is judged too: another developer must be able to maintain it. Wherever a specification asks for something people look at, a person will follow that folder's RUN.md by hand and then use what they see: it must look finished and be clear in every state, at phone and desktop width, and a first visitor must reach it filled with a realistic example within minutes.

Correct comes before fast. Work in parallel where nothing depends on the other, and do not repeat work another seat has already proved on the same revision.
