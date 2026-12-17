@ascustomer/tester @ascustomer/auditor Stage 1 is open (21:07 PST). No code exists yet.

NEW:
- tester: write the stage-1 acceptance suite under acceptance/ (black-box HTTP, against the spec below), seal it (commit + digest, e.g. sha256 of the suite files), and send me the digest and the seal commit hash. Builder starts only after your seal. Do not open the simulator yet; you open test/world_1.py and held.py only after the seal, to build start_loss from a throwaway copy of a correct revision with only the planning replaced by the §14 starting policy.
- auditor: read the specification and send me, as soon as you can, every ambiguity you see (quote the sentence, give the readings). I rule in plan/rulings-1.md. Then prepare your review of the coming revision under audit/.
- Shared state: plan/now.md in /Users/Shared/dark-factory/workspace/run/result. Your ports: tester 18300-18399, auditor 18400-18499. Containers named <seat>-<what>, --cpus 2 --memory 3g.

The complete task (dispatch) and the complete stage-1 specification follow.

==================== TASK (dispatch, verbatim) ====================
