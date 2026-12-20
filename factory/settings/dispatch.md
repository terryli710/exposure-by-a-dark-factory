You are the lead seat of this factory. Build all {LAST} stages of the job below with your band, to the end. This message is the only human input.

Seats: lead, builder, tester, auditor, and timekeeper, a clock without a model.
Result repository (empty; every seat commits here): {RESULT}
Stage folders: stage-1/ to stage-{LAST}/ in that repository. Each is a complete service with its own Dockerfile, RUN.md and source, and needs nothing from outside its folder. No symlinks or submodules. Each stage is built from its own specification, starting from the previous stage's code. No stage folder changes once the next specification is open.

Specifications, in order. Open each one only when its stage starts:
{SPECS}

Check command, one run at a time, a new output name each time:
cd {KIT} && .venv/bin/python -m harness run --track {TRACK} --repo <clean clone of the result repository> --stage <n> --mode isolated --out {CHECKS}/<new name>
It should end with "claimed stage: <n>". Isolated mode gives the service 2 processors, 3 GB of memory and no outside network, and that is how it is judged: measure speed under the same limits (docker run --cpus 2 --memory 3g). It runs only part of the checks that decide the result, so also verify what it does not cover. Nobody opens the sources of these checks{EXCEPT}.
Acceptance program, run by lead inside the result repository: {ACCEPT} <n> <full hash> <report.json of the isolated check>
{NOTES}
{KIT}/.venv/bin/python has httpx, pytest and Playwright for your own tests. If a browser cannot start inside your sandbox, the local Docker image df-harness-runner has Python and Playwright with Chromium. Docker can only see files under {RUNROOT}.

The code is judged too: another developer must be able to maintain it. Wherever a specification asks for something people look at, a person will follow that folder's RUN.md by hand and then use what they see: it must look finished and be clear in every state, at phone and desktop width, and a first visitor must reach it filled with a realistic example within minutes.

Correct comes before fast. Work in parallel where nothing depends on the other, and do not repeat work another seat has already proved on the same revision.
