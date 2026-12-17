#!/bin/bash
# Stage-4 acceptance suite (stage-1..3 tests stay in force, adapted to records with amended_day, withdrawn_day,
# accepted_until and the 14-day window for late scans). Usage: run.sh <stage-folder>
# Builds the folder's Dockerfile, starts two containers (2 CPU, 3 GB each, PORT honoured), checks the 60 s start
# limit, runs the functional tests and then the dashboard (Chromium in the df-harness-runner image, sharing the
# first container's network) on one, and the restart + full-size tests on the other, side by side.
# Exits non-zero on any failure. Set NO_CACHE=1 to build without cache.
set -u
STAGE=$(cd "${1:?usage: run.sh <stage-folder>}" && pwd) || exit 2
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PY:-/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/.venv/bin/python}
TAG="tester-s4img:$$"
A=tester-s4a; B=tester-s4b; UI=tester-s4ui; UIIMG=${UIIMG:-df-harness-runner}; PA=${PA:-18302}; PB=${PB:-18303}; INNER=9123
export PYTHONDONTWRITEBYTECODE=1

cleanup() {
  docker rm -f "$A" "$B" "$UI" >/dev/null 2>&1
  docker rmi -f "$TAG" >/dev/null 2>&1
}
trap cleanup EXIT

echo "== build $STAGE"
docker build ${NO_CACHE:+--no-cache} -q -t "$TAG" "$STAGE" || { echo "BUILD FAILED"; exit 2; }

start() {  # name port
  docker rm -f "$1" >/dev/null 2>&1
  docker run -d --name "$1" --cpus 2 --memory 3g -e PORT=$INNER -p 127.0.0.1:$2:$INNER "$TAG" >/dev/null \
    || { echo "container $1 did not start"; return 1; }
  local t0=$(date +%s)
  while :; do
    [ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = "true" ] || { echo "container $1 exited"; docker logs --tail 30 "$1"; return 1; }
    if curl -s -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:$2/health" | grep -q '^200$'; then
      echo "$1 healthy after $(( $(date +%s) - t0 )) s"; return 0
    fi
    [ $(( $(date +%s) - t0 )) -gt 60 ] && { echo "FAIL: $1 not healthy within 60 s (§2)"; return 1; }
    sleep 0.3
  done
}

start "$A" $PA || exit 1
start "$B" $PB || exit 1

run_group() {  # port container logfile tests...
  local port=$1 cont=$2 log=$3; shift 3
  ( cd "$HERE" && BASE_URL="http://127.0.0.1:$port" CONTAINER="$cont" \
      "$PY" -m pytest -p no:cacheprovider -q -rf --tb=short "$@" ) >"$log" 2>&1
}

LOGDIR=${LOGDIR:-$(mktemp -d "${TMPDIR:-/tmp}/s4suite.XXXX")}
ui_group() {  # logfile
  mkdir -p "$LOGDIR/shots"
  timeout 300 docker run --rm --name "$UI" --cpus 2 --memory 3g --network "container:$A" \
    -v "$HERE:/suite:ro" -v "$LOGDIR/shots:/shots" -w /suite \
    -e BASE_URL="http://127.0.0.1:$INNER" -e SHOTS=/shots -e PYTHONDONTWRITEBYTECODE=1 \
    "$UIIMG" python -m pytest -p no:cacheprovider -q -rf --tb=short test_dashboard.py >"$1" 2>&1
}

( run_group $PA "$A" "$LOGDIR/a.log" test_validation.py test_auth.py test_domain.py test_idempotency.py \
    test_transfer.py test_random.py test_concurrency.py \
    test_eco.py test_versions.py test_yank_freeze.py test_plans2.py test_upgrade.py \
    test_requires.py test_asof.py test_upgrade3.py \
    test_amend.py test_since.py test_late.py test_known.py test_accept.py test_random4.py \
    test_concurrency4.py test_upgrade4.py test_fuzz4.py; ra=$?
  ui_group "$LOGDIR/ui.log"; ru=$?
  [ $ra -eq 0 ] && [ $ru -eq 0 ] ) &
PIDA=$!
run_group $PB "$B" "$LOGDIR/b.log" test_restart.py test_restart4.py test_scale.py test_scale2.py test_scale3.py \
    test_scale4.py &
PIDB=$!
# watchdog: the whole suite has an end
( for _ in $(seq 600); do sleep 1; kill -0 $PIDA 2>/dev/null || kill -0 $PIDB 2>/dev/null || exit 0; done
  kill $PIDA $PIDB 2>/dev/null ) >/dev/null 2>&1 &
WD=$!
wait $PIDA; RA=$?
wait $PIDB; RB=$?
kill $WD 2>/dev/null
echo "== functional (exit $RA)"; tail -n 40 "$LOGDIR/a.log"
echo "== dashboard"; tail -n 30 "$LOGDIR/ui.log"
echo "== restart + full size (exit $RB)"; tail -n 40 "$LOGDIR/b.log"
echo "logs: $LOGDIR"
if [ $RA -eq 0 ] && [ $RB -eq 0 ]; then echo "SUITE PASSED"; exit 0; fi
echo "SUITE FAILED"; exit 1
