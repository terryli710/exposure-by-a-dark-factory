# builder notes — stage 1

State: fedf8af REJECTED (rejection 1). c33493f fix, 9158280 attempt 1 (auditor ACCEPT;
tester mean 46.9 vs 40.7). Attempt 2 (last of stage 1) = preventive upgrades in spare
slots, committed on top with the .pyc finally untracked (c33493f had not removed it: the
`git commit -- <path>` took the file pytest had re-created). Both judges ACCEPT bcbb4a1.
N1 (tester, maintainability): RUN.md's pytest command stopped at collecting
test_internal.py (no app/numpy outside the image). Fixed: tests/conftest.py puts stage-1 on
sys.path and leaves test_internal.py out with a header line naming the in-image command when
app cannot be imported; RUN.md documents both commands. app/ and planner untouched.
Verified: RUN.md commands word for word (port 18200) → 14 passed + header line; in-image
unittest → 3 OK. Waiting for: recheck of the N1 commit.

## Fix request on fedf8af (lead fbb7807c + 3f2ce41e) and what was done
- F1 (R16): app/api.py `_caller` accepts only `auth.startswith("Bearer ")`, token = the rest,
  no strip, no case folding. Regression: tests/test_api.py::test_bearer_exact_r16 (lowercase,
  upper case, two spaces, trailing space, tab, no space, "Bearer " alone → 401).
- N2: input steps (path → 404, body/query → 422) turn their own failures into refusals;
  any other exception is a service fault → 500 internal_error with the error shape. A fault
  while applying a write rebuilds memory from the log (nothing was stored, key not
  remembered); if the rebuild fails the process exits. Regression: tests/test_internal.py
  (in-process, run inside the image).
- N5: tests/__pycache__ .pyc removed from git; .gitignore covers __pycache__, .pytest_cache, .claude.
- tests/load/concurrent.py renamed concurrent_load.py (it shadowed the stdlib `concurrent`).
- N4 note: GET /summary is cached between writes (State.summary_cache, cleared by every
  execute), so concurrent summaries no longer each walk all open exposures.
  Regression: tests/test_api.py::test_summary_follows_writes.

## What was run (container builder-s1, --cpus 2 --memory 3g, port 18200)
- attempt 2: pytest 14 passed, test_internal OK; tuning pack small/sparse_long identical
  to the scratch run (25.8 / 42.5 / 31.6 / 18.9), audit None; scenarios as attempt 1.
- attempt-1 top revision: pytest 13 passed, test_internal OK; world_1 seed 1 loss 37,353,827,
  seed 4 33,898,750, audit None (identical to the scratch copy).
- fix revision: pytest tests/test_api.py 13 passed; tests.test_internal 3 OK (in image);
  R16 reproduction from the fix request → 401 for all four variants, 200 for exact;
  kill_restart.py answered 2341, bad 0.
- fedf8af (earlier): harness check pass 8/8 ("claimed stage: 1").
- full_volume.py random 180 0.3: worst scan 21 ms, plan 19 ms, summary 3 ms, exposures 2 ms,
  export 85 ms, import 1.5 s, 298 MiB, restart→healthy 2 s.
- full_volume.py hot 180 1.0 (one package, 2901 releases, 600 advisories × 10 ranges, all
  300 deployments rescanned daily): worst plan 15 ms, export 0.23 s, import 6.4 s (limit
  10 s; over half — adversarial shape), 554 MiB.
- concurrent_load.py (50 threads on the hot state): p99 0.36 s, max 0.37 s, 0 errors.

## Assumptions (beyond rulings)
- Query `deployment_id` checked after `limit`/`after` shape (422 before 404) — auditor: keep.
- Unknown routes/methods → 404 not_found. HEAD treated as GET.

## Open items / known notes
- Import time on the adversarial hot shape is 6.4 s (> half of 10 s). Log only grows.
- Global lock (N1): writes and reads serialise; measured max 0.37 s at 50 in flight.
