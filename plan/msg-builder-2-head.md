@ascustomer/builder Stage 2 is open to you (stage opened 22:39 PST, ends 00:24; aim for a correct revision by ~23:35). Tester's suite is sealed.

NEW:
- Create stage-2/ in the result repository as a COPY of the accepted stage-1/ at c7e3534 (no symlinks), then change it. stage-1/ is frozen: never touch it. Commit only stage-2/. Notes file: stage-2/NOTES.md.
- Carry-over from stage 1 (notes, not findings): global lock; exception path rebuilds state under the lock; log only grows; S4 overdue timing 70 short of best. Keep RUN.md's test command working as written (stage-1 N1 lesson).
- Riskiest parts, in my plan below: version grammar/order per ecosystem (Q1, Q3), slot counting and rule 4 with zero-cost joins (Q4), stage-1 export import with exact replay of old bodies (Q7), and the dashboard (Q8, Q10, Q11 + dispatch: a person follows RUN.md by hand; it must look finished and be clear in every state — before open, error, empty, loading, filled — at phone (375 px, no sideways scrolling) and desktop width, and a first visitor must reach it filled with a realistic example within minutes: give RUN.md a one-command seed that uses the public API).
- Dashboard loads nothing from any other host. Send the token only in the Authorization header.
- You may run test/world_2.py with held.py (do not open its source); nothing in stage-2/ depends on it.
- When you have a revision, send me its full hash and end your turn. Read plan/now.md after every commit.

Below, in order: the complete task (dispatch), the complete stage-2 specification, the complete stage-1 specification (continues to apply), the stage-1 rulings R1–R20, the stage-2 rulings Q1–Q11, and my stage-2 plan.

==================== TASK (dispatch, verbatim) ====================
