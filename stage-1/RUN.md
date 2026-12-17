# Exposure — stage 1

Build and start (the service listens on `$PORT`, state is kept in `/data` inside the container):

```sh
docker build -t exposure-s1 stage-1
docker run -d --name exposure-s1 --cpus 2 --memory 3g -e PORT=8080 -p 8080:8080 exposure-s1
curl -s localhost:8080/health
```

Tests (need a running service; Python with httpx and pytest):

```sh
EXPOSURE_URL=http://localhost:8080 python -m pytest -q stage-1/tests
```

Layout: `app/server.py` HTTP transport, `app/api.py` routing and the §4 check order,
`app/bodies.py` body validation, `app/service.py` retries/log replay/transfer,
`app/state.py` domain state, `app/planner.py` daily plans, `app/store.py` durable log.
