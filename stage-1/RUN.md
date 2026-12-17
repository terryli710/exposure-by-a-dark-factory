# Exposure — stage 1

Build and start (the service listens on `$PORT`, state is kept in `/data` inside the container):

```sh
docker build -t exposure-s1 stage-1
docker run -d --name exposure-s1 --cpus 2 --memory 3g -e PORT=8080 -p 8080:8080 exposure-s1
curl -s localhost:8080/health
```

Tests, from the repository root. The HTTP tests need the running service above and
Python with httpx and pytest:

```sh
EXPOSURE_URL=http://localhost:8080 python -m pytest -q stage-1/tests
```

`tests/test_internal.py` (fault handling, in-process) imports `app/`, which needs numpy.
Without it, pytest leaves that file out and names it in the report header. Run it inside
the image built above:

```sh
docker run --rm -v "$PWD/stage-1/tests:/srv/tests" exposure-s1 python -m unittest tests.test_internal
```

Layout: `app/server.py` HTTP transport, `app/api.py` routing and the §4 check order,
`app/bodies.py` body validation, `app/service.py` retries/log replay/transfer,
`app/state.py` domain state, `app/planner.py` daily plans, `app/store.py` durable log.
