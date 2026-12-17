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


def test_kill_keeps_ecosystems_yanks_and_freezes(api):
    """§2 state survives SIGKILL, for the stage-2 writes: releases in an ecosystem, a yank, a freeze, a refused yank
    and a refused freeze (Q5: the 404 is remembered); every answer replays after the restart."""
    ok(api.release("libz", "1.0", 0, eco="heron"))
    ok(api.release("libz", "2.0", 0, eco="heron"))
    ok(api.release("libz", "3.0", 0, eco="heron"))
    ok(api.advisory("A1", "libz", [R(None, "2.0")], 95, 0, eco="heron"))
    ok(api.scan("d1", {("heron", "libz"): "1.0"}, 0))
    ok(api.scan("d2", {("heron", "libz"): "1.0"}, 0))
    r_y = api.yank("libz", "2.0.0", 1, eco="heron", key="k-y")
    ok(r_y, 200)
    r_y2 = api.yank("libz", "2", 1, eco="heron", key="k-y2")
    err(r_y2, 409, "already_yanked")
    r_f = api.freeze("d2", 3, 3, 1, key="k-f")
    ok(r_f, 201)
    r_f2 = api.freeze("d3", 3, 3, 1, token=T1, key="k-f2")
    err(r_f2, 404, "not_found")
    before = (api.exposures_all(), api.summary(), ok(api.get("/deployments/d1", OPS)))
    hard_restart()
    a = Api()
    assert (a.exposures_all(), a.summary(), ok(a.get("/deployments/d1", OPS))) == before
    for key, r, fn in (("k-y", r_y, lambda k: a.yank("libz", "2.0.0", 1, eco="heron", key=k)),
                       ("k-y2", r_y2, lambda k: a.yank("libz", "2", 1, eco="heron", key=k)),
                       ("k-f", r_f, lambda k: a.freeze("d2", 3, 3, 1, key=k)),
                       ("k-f2", r_f2, lambda k: a.freeze("d3", 3, 3, 1, token=T1, key=k))):
        r2 = fn(key)
        assert (r2.status_code, r2.json()) == (r.status_code, r.json()), key
    err(a.yank("libz", "2.0", 2, eco="heron"), 409, "already_yanked")
    p = ok(a.plan(3, 5), 201)["plan"]          # d2 frozen; 2.0 yanked: only d1 to 3.0
    assert [(u["deployment_id"], u["ecosystem"], u["package"], u["version"]) for u in p["upgrades"]] == \
        [("d1", "heron", "libz", "3.0")]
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


def test_kill_keeps_requirements_and_history(api):
    """§2 with stage 3: requirements and the past survive SIGKILL; every as_of read answers as before."""
    req = [{"package": "libz", "range": R("1.0.0", None)}]
    ok(api.release("libz", "1.0.0", 0))
    r_app = api.release("app", "1.0.0", 0, requires=req, key="k-app")
    ok(r_app)
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 95, 1))
    ok(api.scan("d1", {"libz": "1.0.0"}, 2))
    ok(api.scan("d1", {"libz": "1.0.0", "app": "1.0.0"}, 3))
    ok(api.change("d1", 4, criticality=1, windows=[1]))
    ok(api.exploited("A1", 5))
    before = {a: (api.exposures_all(as_of=a), api.summary(as_of=a), api.deployment("d1", as_of=a)) for a in range(6)}
    hard_restart()
    a = Api()
    for d, v in before.items():
        assert (a.exposures_all(as_of=d), a.summary(as_of=d), a.deployment("d1", as_of=d)) == v, d
    r2 = a.release("app", "1.0.0", 0, requires=req, key="k-app")
    assert (r2.status_code, r2.json()) == (r_app.status_code, r_app.json())
    assert r2.json()["release"]["requires"] == req
    err(a.get("/summary", OPS, params={"as_of": 6}), 422, "validation_failed")
    a.close()
