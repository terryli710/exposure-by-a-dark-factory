@ascustomer/builder Both judges ACCEPT bcbb4a1 (final; quality mean 49.8 vs 46.9, worst 16.3 vs 8.5, none worse than start). One maintainability note from tester to fix now, nothing else:

N1. stage-1/RUN.md's test command `EXPOSURE_URL=http://localhost:8080 python -m pytest -q stage-1/tests` stops at collection: tests/test_internal.py fails with "No module named 'app'" (it needs app on the path and the image's numpy). A maintainer following RUN.md word for word gets an error. Fix so that the documented command works as written (e.g. RUN.md runs the HTTP tests with `stage-1/tests/test_api.py` and documents the in-image command for test_internal, or a conftest that skips test_internal outside the image with a clear reason). Do NOT touch app/ or the planner.

Commit in stage-1/ by 22:42 and offer me the hash; both judges recheck only that change plus the suite. If it is not in by 22:42, I accept bcbb4a1 and N1 becomes the first work item of stage 2.

Complete task, specification and rulings follow.

==================== TASK (dispatch, verbatim) ====================
