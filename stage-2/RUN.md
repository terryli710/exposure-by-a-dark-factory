# Exposure — stage 2

Build and start (the service listens on `$PORT`; state is kept in `/data` inside the container):

```sh
docker build -t exposure-s2 stage-2
docker run -d --name exposure-s2 --cpus 2 --memory 3g -e PORT=8080 -p 8080:8080 exposure-s2
curl -s localhost:8080/health
```

Load the realistic example through the public API. This replaces all state. It needs Python 3
and nothing else:

```sh
python3 stage-2/seed_example.py http://localhost:8080
```

Then open **http://localhost:8080/dashboard**, type the operations token **`ops-demo`** and
choose **Open**. The example is a 12-deployment fleet of 4 teams at day 40. It has packages in
all four ecosystems, 10 advisories (some exploited, some overdue), a yank and a freeze.
The service does not depend on the seed script.

Tests, from the repository root. The HTTP tests need the running service above, plus Python
with httpx and pytest. They reset the service's state:

```sh
EXPOSURE_URL=http://localhost:8080 python -m pytest -q stage-2/tests
```

`tests/test_internal.py` (fault handling) and `tests/test_versions.py` (version grammar and
order) run in-process. They import `app/`, which needs numpy. Without numpy, pytest leaves
them out and names them in the report header. Run them inside the image built above:

```sh
docker run --rm -v "$PWD/stage-2/tests:/srv/tests" exposure-s2 python -m unittest tests.test_internal tests.test_versions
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
| `app/store.py` | Durable log and export formats |
| `app/dashboard.py` | The self-contained `/dashboard` page |

`tests/fixtures/` holds an export made by the accepted stage-1 service, together with the
responses that service gave.
