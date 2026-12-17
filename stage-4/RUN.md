# Exposure — stage 3

Build and start (the service listens on `$PORT`; state is kept in `/data` inside the container):

```sh
docker build -t exposure-s3 stage-3
docker run -d --name exposure-s3 --cpus 2 --memory 3g -e PORT=8080 -p 8080:8080 exposure-s3
curl -s localhost:8080/health
```

Load the realistic example through the public API. This replaces all state. It needs Python 3
and nothing else:

```sh
python3 stage-3/seed_example.py http://localhost:8080
```

Then open **http://localhost:8080/dashboard**, type the operations token **`ops-demo`** and
choose **Open**. The example is a 12-deployment fleet of 4 teams at day 40. It has packages in
all four ecosystems, releases that require other packages (so exposures show `via`, and
the daily plans move required packages together), 10 advisories (some exploited, some
overdue), a yank and a freeze. To see the past, add `as_of`, for example
`curl -s -H 'Authorization: Bearer ops-demo' 'localhost:8080/summary?as_of=30'`.
The service does not depend on the seed script.

Tests, from the repository root. The HTTP tests need the running service above, plus Python
with httpx and pytest. They reset the service's state:

```sh
EXPOSURE_URL=http://localhost:8080 python -m pytest -q stage-3/tests
```

`tests/test_internal.py` (fault handling), `tests/test_versions.py` (version grammar and
order) and `tests/test_rule4.py` (rule 4 against a brute-force oracle, the trap cases and
the planted instances of known limit KL1) run in-process. They import `app/`, which needs
numpy. Without numpy, pytest leaves them out and names them in the report header. Run them
inside the image built above:

```sh
docker run --rm -v "$PWD/stage-3/tests:/srv/tests" exposure-s3 python -m unittest tests.test_internal tests.test_versions tests.test_rule4
```

Layout:

| File | Role |
|---|---|
| `app/server.py` | HTTP transport |
| `app/api.py` | Routing and the §4 check order |
| `app/bodies.py` | Body validation |
| `app/validate.py` | Field rules |
| `app/versions.py` | Grammar and order of the four ecosystems |
| `app/service.py` | Retries, log replay, transfer, stage-1 import replay |
| `app/state.py` | Domain state |
| `app/planner.py` | Daily plans with shared slots, yanks and freezes |
| `app/rule3.py` | Rule 3 with requirements: the search for allowed sets of upgrades |
| `app/complete.py` | Rule 4 completion: the exact search for an allowed set of one deployment (arc consistency, cost bound, budgeted search) |
| `app/cdcl.py` | The conflict-learning search `complete.py` hands hard questions to |
| `app/graph.py` | Requirement edges and `via` |
| `app/history.py` | Closed exposures, for `as_of` reads |
| `app/store.py` | Durable log and export formats |
| `app/dashboard.py` | The self-contained `/dashboard` page |

`tests/fixtures/` holds exports made by the accepted stage-1 and stage-2 services, together
with the responses those services gave. `tests/load/` holds the measurement scripts named
in NOTES.md (full volume, freezes, adversarial requirements, kill during scans); they are
not part of the test run.
