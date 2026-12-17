# builder notes — stage 1

State: first revision offered to lead (hash in the offer message / git log "stage-1: notes").
Waiting for: tester/auditor verdicts via lead.

## What was run (container builder-s1, --cpus 2 --memory 3g, port 18200)
- `pytest stage-1/tests` (11 API tests): pass.
- harness check on clean clone of 1bd6913: stage 1 pass 8/8 ("claimed stage: 1").
- tests/load/kill_restart.py: SIGKILL during a stream of releases; every answered response
  replays identically after restart, every unanswered key gets 201 (R19). bad=0.
- tests/load/full_volume.py random 180 0.3: worst scan 21 ms, plan 19 ms, summary 3 ms,
  exposures 2 ms, export 85 ms, import 1.5 s, 298 MiB, restart→healthy 2 s, summary equal after.
- tests/load/full_volume.py hot 180 1.0 (one package with 2901 releases, all 600 advisories
  on it with 10 ranges, all 300 deployments rescanned daily with all 30 packages changed,
  ~54k scans): worst scan 25 ms, plan 15 ms, summary 13 ms, exposures 17 ms, export 0.23 s
  (83 MB), import 6.4 s (limit 10 s; over half — adversarial shape), 554 MiB,
  restart→healthy 6.3 s.
- tests/load/concurrent.py (50 threads on the hot state): p99 0.36 s, max 0.37 s, 0 errors.

## Assumptions (beyond rulings)
- Bearer scheme matched case-insensitively (RFC 7235), one or more spaces.
- Query `deployment_id` checked after `limit`/`after` shape (422 before 404).
- Unknown routes/methods → 404 not_found. HEAD treated as GET.
- An unexpected exception while applying a request → state rebuilt from the log, 422.
  A failed log write → process exits (memory no longer matches disk).

## Open items
- Import time on the adversarial hot shape is 6.4 s (> half of 10 s).
