# Every rejection in official-a

Times PT, 16-17 December 2026. Message ids are those in room.json. The event check on each rejected revision is in evidence/checks/.

| Stage | Revision | Verdict files | Messages that carried the rejection | The event check on that revision | Fix commits |
|---|---|---|---|---|---|
| 1 | fedf8af | acceptance/verdicts/stage-1-fedf8afeafc305276d666dce682555992b01c0ff.md (tester REJECT), audit/verdicts/stage-1-fedf8afeafc305276d666dce682555992b01c0ff.md (auditor REJECT) | 21:58:00 tester fa14ed62-63d9-4051-a9a5-dd4b428913f8; 21:58:19 auditor 6a66e23e-ec48-4a0f-9f46-7995e0126449 | run by tester: evidence/checks/tester-1-fedf8afe-214505/report.json, isolated, claims stage 1 | c33493f (22:02) |
| 3 | aa61f7b | acceptance/verdicts/stage-3-aa61f7b954a54302b68d082ca45ac4697498143f.md (tester REJECT; auditor stopped, sent partial findings without a file) | 01:42:25 tester dd11c168-b287-4ee0-9f7e-30853fc50368 | run by lead: evidence/checks/lead-s3-aa61f7b/report.json, isolated, claims stage 3 | 7cefac5 (01:47, days), 5a71948 (02:08, rule 4) |
| 3 | 14ac806 | audit/verdicts/stage-3-14ac806a319734c63af335025856d53b373e5f0d.md (auditor REJECT) | 02:18:15 auditor 8d216025-f811-43a9-9089-465a3063c0ac (first finding); 02:30:16 auditor 12ecd2bb-6904-46a6-80cf-dfba7e985748 (verdict) | run by lead: evidence/checks/lead-s3-14ac806/report.json, claims stage 3 | 7b57413 (02:19, summary), bb2b186 (02:36, rule 4) |
| 4 | 4be71fa | audit/verdicts/stage-4-4be71fac34ba45982376b3b8072a30a99868494b.md (auditor REJECT) | 05:05:09 auditor 73c07d44-9b32-406a-b54a-840ae0bc34f5; 05:05:26 auditor 7c64fdb8-c87c-429b-9b64-fbd96f208d3b | run by lead: evidence/checks/lead-s4-4be71fa/report.json, claims stage 4 | 62c52d8 (06:07, rule 4) |
| 4 | 4ee6748 | audit/verdicts/stage-4-4ee67480fdc8228950641d825692a00b207a0f0e.md (auditor REJECT) | 06:23:09 auditor 379e2837-5b53-4efb-a6bc-8d1549dc2039; 06:23:24 auditor fe5ae81f-5add-42a6-bece-5ab9e597d2fe | run by lead: evidence/checks/lead-s4-4ee6748/report.json, claims stage 4 | none for the rule: lead recorded it as known limit KL1 (accepted/stage-4.txt); f6d8611 (06:24) is a dashboard fix |

factory/bin/run-report gives the same five rejections (evidence/run-report.md); it names only the next commit under the stage folder as the fix.
