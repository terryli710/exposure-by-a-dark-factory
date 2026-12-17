"""§2 'State survives a restart of the container, including one that gives the process no chance to shut down:
every response the service has sent stays true after it.' §12 'A repeat is recognised after a restart.'"""
import concurrent.futures as cf
import threading

import httpx

from lib import BASE, FEED, OPS, SCAN, T1, Api, err, hard_restart, new_key, ok, world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


def test_kill_after_each_write_kind(api):
    """Every kind of acknowledged write survives SIGKILL right after its response; replays survive too."""
    r_rel = api.release("libz", "1.0.0", 1, key="k-rel")
    ok(r_rel)
    ok(api.release("libz", "2.0.0", 1))
    r_adv = api.advisory("A1", "libz", [R(None, "2.0.0")], 80, 2, key="k-adv")
    ok(r_adv)
    r_scan = api.scan("d1", {"libz": "1.0.0"}, 3, key="k-scan")
    ok(r_scan)
    ok(api.exploited("A1", 4))
    ok(api.change("d1", 5, criticality=5))
    ok(api.post("/tokens", OPS, {"team_id": "t1", "token": "t1-x", "day": 5}))
    r_plan = api.plan(6, 3, key="k-plan")
    ok(r_plan)
    r_last = api.release("libz", "3.0.0", 7, key="k-last")
    ok(r_last)
    before = (api.exposures_all(), api.summary(), ok(api.get("/deployments/d1", OPS)))
    hard_restart()
    a = Api()
    assert (a.exposures_all(), a.summary(), ok(a.get("/deployments/d1", OPS))) == before
    err(a.release("libz", "3.0.0", 7), 409, "already_released")
    err(a.release("libz", "4.0.0", 6), 409, "stale_time")
    err(a.plan(6, 3), 409, "stale_time")
    err(a.get("/deployments/d1", T1), 401, "unauthenticated")
    ok(a.get("/deployments/d1", "t1-x"))
    for key, r, fn in (("k-rel", r_rel, lambda k: a.release("libz", "1.0.0", 1, key=k)),
                       ("k-adv", r_adv, lambda k: a.advisory("A1", "libz", [R(None, "2.0.0")], 80, 2, key=k)),
                       ("k-scan", r_scan, lambda k: a.scan("d1", {"libz": "1.0.0"}, 3, key=k)),
                       ("k-plan", r_plan, lambda k: a.plan(6, 3, key=k)),
                       ("k-last", r_last, lambda k: a.release("libz", "3.0.0", 7, key=k))):
        r2 = fn(key)
        assert (r2.status_code, r2.json()) == (r.status_code, r.json()), key
    a.close()


def test_kill_during_concurrent_writes(raw_api):
    """Restart in the middle of work: every request that got a response is still true after SIGKILL; retries of
    the unanswered ones with the same keys converge to one release each."""
    api = raw_api
    api.reset(world())
    stop = threading.Event()
    answered = {}
    lock = threading.Lock()
    keys = {i: new_key() for i in range(4000)}

    def writer(start):
        with httpx.Client(base_url=BASE, timeout=5) as c:
            for i in range(start, 4000, 8):
                if stop.is_set():
                    return
                try:
                    r = c.post("/releases", headers={"Authorization": "Bearer " + FEED,
                                                     "Idempotency-Key": keys[i]},
                               json={"package": "p%d" % (i % 50), "version": "1.0.%d" % i, "day": 0})
                except httpx.HTTPError:
                    return
                with lock:
                    answered[i] = r.status_code

    with cf.ThreadPoolExecutor(8) as ex:
        futs = [ex.submit(writer, s) for s in range(8)]
        while len(answered) < 300 and not all(f.done() for f in futs):
            threading.Event().wait(0.01)
        hard_restart_thread = ex.submit(hard_restart)
        hard_restart_thread.result()
        stop.set()
        for f in futs:
            f.result()
    a = Api()
    acked = [i for i, s in answered.items() if s == 201]
    assert acked
    for i in acked:
        err(a.release("p%d" % (i % 50), "1.0.%d" % i, 0), 409, "already_released")
    # retry everything not acknowledged, with the original keys: each ends released exactly once
    for i in range(4000):
        if i in answered:
            continue
        r = a.post("/releases", FEED, {"package": "p%d" % (i % 50), "version": "1.0.%d" % i, "day": 0}, key=keys[i])
        assert r.status_code == 201, r.text
        if i > max(answered) + 50:
            break
    a.close()
