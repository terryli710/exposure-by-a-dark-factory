# Exposure — stage 4

Build and start (the service listens on `$PORT`; state is kept in `/data` inside the container):

```sh
docker build -t exposure-s4 stage-4
docker run -d --name exposure-s4 --cpus 2 --memory 3g -e PORT=8080 -p 8080:8080 exposure-s4
curl -s localhost:8080/health
```

Load the realistic example through the public API. This replaces all state. It needs Python 3
and nothing else:

```sh
python3 stage-4/seed_example.py http://localhost:8080
```

Then open **http://localhost:8080/dashboard**, type the operations token **`ops-demo`** and
choose **Open**. The example is a 12-deployment fleet of 4 teams at day 40. It has packages in
all four ecosystems, releases that require other packages (so exposures show `via`, and
the daily plans move required packages together), advisories (some exploited, some
overdue), a yank and a freeze. Stage 4 adds:

- an amendment (EXP-2026-0163 raised to severity 91 on day 37, with new ranges);
- a withdrawal (EXP-2026-0182 on day 38);
- an exploited flag with `since` (EXP-2026-0131 flagged on day 39, exploited since day 35);
- a late scan (label-svc, sent on day 39 and dated day 36);
- two acceptances (label-svc / EXP-2026-0178 until day 60, etl-nightly / EXP-2026-0150 until
  day 48), shown as "accepted to N" on the dashboard.

The dashboard shows the risk over the last 14 days. To read the past, add `as_of`; to read it
as it was known on a day, add `known` as well, for example:

```sh
curl -s -H 'Authorization: Bearer ops-demo' 'localhost:8080/summary?as_of=36'
curl -s -H 'Authorization: Bearer ops-demo' 'localhost:8080/summary?as_of=36&known=38'
```

The second read leaves out the late scan, the late flag and everything else accepted after the
first request dated after day 38. The service does not depend on the seed script.

Tests, from the repository root. The HTTP tests need the running service above, plus Python
with httpx and pytest. They reset the service's state:

```sh
EXPOSURE_URL=http://localhost:8080 python -m pytest -q stage-4/tests
```

`tests/test_internal.py` (fault handling), `tests/test_versions.py` (version grammar and
order), `tests/test_rule4.py` (rule 4 against a brute-force oracle, the trap cases, the
SAT search against trying every assignment and the planted instances of KL1) and `tests/test_timeline.py`
(exposure runs worked out step by step, after late scans and from scratch, all equal) run
in-process. They import `app/`, which needs numpy. Without numpy, pytest leaves them out and
names them in the report header. Run them inside the image built above:

```sh
docker run --rm -v "$PWD/stage-4/tests:/srv/tests" exposure-s4 python -m unittest tests.test_internal tests.test_versions tests.test_rule4 tests.test_timeline
```

Layout:

| File | Role |
|---|---|
| `app/server.py` | HTTP transport |
| `app/api.py` | Routing and the §4 check order |
| `app/bodies.py` | Body validation |
| `app/validate.py` | Field rules |
| `app/versions.py` | Grammar and order of the four ecosystems |
| `app/service.py` | Retries, log replay, transfer, stage-1/2/3 import replay |
| `app/state.py` | Domain state: deployments, scans by moment, advisory timelines, flags, acceptances |
| `app/timeline.py` | Exposures as runs over moments; reworking a deployment after a late scan |
| `app/reads.py` | `/exposures` and `/summary` over the runs, with `as_of` and `known` |
| `app/planner.py` | Daily plans with shared slots, yanks, freezes, accepted exposures left off |
| `app/rule3.py` | Rule 3 with requirements: the search for allowed sets of upgrades |
| `app/complete.py` | Rule 4 completion: the exact search for an allowed set of one deployment (arc consistency, cost bound, short search) |
| `app/satsearch.py` | The SAT encoding of one completion question, solved by Glucose 4 (python-sat) when the short search does not settle it |
| `app/notes.py` | `GET /dashboard/notes` (operations token): amended days, withdrawn count, closing version per open exposure, for the screen |
| `app/graph.py` | Requirement edges and `via` |
| `app/store.py` | Durable log and export formats |
| `app/dashboard.py` | The self-contained `/dashboard` page |

`tests/fixtures/` holds exports made by the accepted stage-1, stage-2 and stage-3 services,
together with the responses those services gave. `tests/load/` holds the measurement scripts
named in NOTES.md (full volume, `full_volume4.py` with late scans and known reads, freezes,
adversarial requirements, kill during scans, `kill4.py` killing the service during stage-4
writes); they are not part of the test run.
