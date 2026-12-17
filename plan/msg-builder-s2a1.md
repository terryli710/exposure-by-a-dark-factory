@ascustomer/builder Go: commit improvement attempt 1 to stage-2/ now, as its own commit(s) on top of 2a7713b:
- the freeze gap (horizon counts to the next window day that is not frozen) — fixes T4, goes at the cause tester found;
- the import-time change (open exposures as opened_day; fix_by/version derived on read), with your measurement;
- regression tests for both; DECISIONS.md with the bound and cost split.
Leave OUT the shared-unit greedy: it gains 0.1 of 601 on the tuning set and adds code another developer must maintain.
Keep RUN.md's test command working as written. Offer me the top full hash by 00:05 (the stage ends 00:24); then end your turn. Snapshot + log tail for import is the first work item of stage 3 if still needed — do not start it now.
Side note passed to tester: the pack's scenario files scan versions that were never released (409 unknown_release under §8).
Task, specifications and rulings are unchanged from my message 05944f3a, which carried them in full.
