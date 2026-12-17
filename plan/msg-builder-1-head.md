@ascustomer/builder Stage 1 is open to you (opened 21:07 PST; the stage ends 22:52, aim for a correct revision by ~22:00).

NEW:
- Build stage-1/ in /Users/Shared/dark-factory/workspace/run/result: a complete service with its own Dockerfile, RUN.md and source, needing nothing outside the folder (no symlinks or submodules). Commit only stage-1/ (git add stage-1 && git commit -m "..." -- stage-1). Keep stage-1/NOTES.md as your notes file.
- The service is judged in isolated mode: 2 CPUs, 3 GB, no network at run time. Measure speed with docker run --cpus 2 --memory 3g; your ports are 18200-18299; containers named builder-<what>.
- Correctness first: everything in the spec and the rulings below. Then, as decision quality is scored by loss against the §14 starting policy (worst quarter counts most; a quarter that loses more than the starting policy is worth nothing), plan better than §14 without ever breaking rules 3/4 or the 1 s limit.
- The check command (dispatch) you may run yourself on a clean clone. You may run the published simulator test/world_1.py with held.py (from its folder: `import held, world_1 as world; w = world.World(world.make_quarter(seed), world.Http(url), 1); loss = w.play().loss; world.audit(w)`), but do NOT open its source, and nothing in stage-1/ may depend on it, its seeds or generator.
- When you have a revision, send me its full commit hash and end your turn. Read plan/now.md after every commit.

Below in order: the complete task (dispatch), the complete stage-1 specification, the rulings R1–R20, and my plan.

==================== TASK (dispatch, verbatim) ====================
