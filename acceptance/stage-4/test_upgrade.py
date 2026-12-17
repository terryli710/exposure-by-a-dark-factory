"""Stage-2 "Upgrades" (continues in stage 3, which "also accepts" stage-2 exports): "POST /_test/import also accepts a document exported by the stage-1 service. Every package in
it is in plain, and the quarter continues from where the export left it. A response completed before the export is
repeated exactly as it was." Fixtures were exported by the accepted stage-1 service (c7e3534, Q7) with
tester/gen_s1_fixtures.py; each holds the world, the keyed requests with their responses, the export and the reads
answered at export time. Also the stage-2 export round trip with ecosystems, yanks and freezes (§13 continues)."""
import gzip
import json
import os
import random
import time

import pytest

from lib import FEED, OPS, SCAN, T2, Api, Model, err, ok, world

HERE = os.path.dirname(os.path.abspath(__file__))
R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


def _load(name):
    p = os.path.join(HERE, "fixtures", name)
    if name.endswith(".gz"):
        with gzip.open(p, "rt") as f:
            return json.load(f)
    with open(p) as f:
        return json.load(f)


def _plain(rec):
    """A stage-1 record as stage 2 shows it: "ecosystem": "plain" beside every package."""
    if isinstance(rec, list):
        return [_plain(x) for x in rec]
    if not isinstance(rec, dict):
        return rec
    out = {k: _plain(v) for k, v in rec.items()}
    if "package" in rec:
        out["ecosystem"] = "plain"
    if "opened_day" in rec:            # stage 3: an exposure gains via; nothing requires anything, so it is top-level
        out["via"] = [rec["package"]]
        out["accepted_until"] = None     # stage 4: no acceptances in an old document
    if "published_day" in rec:         # stage 4: its advisories were never amended or withdrawn
        out["amended_day"] = None
        out["withdrawn_day"] = None
    return out


def _import(api, doc_text, limit=10.0):
    t0 = time.perf_counter()
    r = api.call("POST", "/_test/import", None, raw=doc_text.encode(), key=None)
    took = time.perf_counter() - t0
    assert r.status_code == 204, (r.status_code, r.text[:300])
    return took


def _check_reads(api, fx):
    o = fx["observe"]
    got = api.exposures_all()
    assert got == _plain(o["exposures"]), "exposures differ after import of a stage-1 export"
    assert api.summary() == o["summary"]
    for d, rec in o["deployments"].items():
        assert ok(api.get("/deployments/" + d, OPS)) == _plain(rec), d
    for a, rec in o["advisories"].items():
        assert ok(api.get("/advisories/" + a, OPS)) == _plain(rec), a


def _replay(api, fx, sample=None):
    """Every completed response is repeated exactly as it was (Q7: no ecosystem key in old responses)."""
    calls = [c for c in fx["calls"] if c["status"] in (200, 201, 409)]
    if sample is not None:
        calls = random.Random(3).sample(calls, min(sample, len(calls)))
    for c in calls:
        r = api.post(c["path"], c["token"], c["body"], key=c["key"])
        assert (r.status_code, r.json()) == (c["status"], c["response"]), "replay of %s %s" % (c["key"], c["path"])
    return calls


def test_import_small_stage1_export(api):
    """Reads after import equal the stage-1 reads with every package in plain; every completed response replays
    exactly; a reused key with another body is refused; tokens, days, plans and flags carry over."""
    fx = _load("s1_small.json")
    ok(api.release("junk", "1.0.0", 0, eco="crane"))          # state before the import is replaced
    _import(api, fx["export"])
    _check_reads(api, fx)
    calls = _replay(api, fx)
    assert len(calls) >= 20
    c = [c for c in calls if c["path"] == "/plans" and c["status"] == 201][0]
    err(api.post("/plans", OPS, {"day": 99, "slots": 7}, key=c["key"]), 409, "idempotency_key_reuse")
    # where the export left it: the highest day, tokens, releases, plans, flags
    err(api.release("x", "1.0.0", 39), 409, "stale_time")
    err(api.get("/deployments/d1", "team1-tok"), 401, "unauthenticated")
    ok(api.get("/deployments/d1", "t1-new"))
    ok(api.get("/deployments/d3", T2))
    err(api.release("libz", "1.0.0", 40), 409, "already_released")
    err(api.release("libz", "1.0.0", 40, eco="plain"), 409, "already_released")
    err(api.plan(7, 1), 409, "stale_time")
    err(api.exploited("A1", 40), 409, "already_exploited")
    err(api.post("/tokens", OPS, {"team_id": "t2", "token": "team1-tok", "day": 40}), 409, "token_taken")
    err(api.yank("libz", "9.0.0", 40), 409, "unknown_release")
    # libz in heron is another package: no releases, no advisories
    ok(api.release("libz", "1.0.0", 40, eco="heron"), 201)
    ok(api.scan("d2", {("heron", "libz"): "1.0.0", "zed": "0.9.0"}, 40))
    assert {(e["deployment_id"], e["advisory_id"], e["ecosystem"]) for e in api.exposures_all(deployment_id="d2")} \
        == {("d2", "A2", "plain")}
    # the quarter continues: plain upgrade planned, fix_by kept, closes on scan
    p = ok(api.plan(41, 5), 201)["plan"]
    assert {(u["deployment_id"], u["ecosystem"], u["package"], u["version"]) for u in p["upgrades"]} >= \
        {("d2", "plain", "zed", "1.0.0")}
    before = {(e["deployment_id"], e["advisory_id"]): e["fix_by"] for e in api.exposures_all()}
    ok(api.scan("d1", {"libz": "2.0.0", "zed": "1.0.0"}, 42))
    after = {(e["deployment_id"], e["advisory_id"]): e["fix_by"] for e in api.exposures_all()}
    assert not any(k[0] == "d1" for k in after)
    assert all(before[k] == v for k, v in after.items())
    ok(api.yank("libz", "2.0.0", 42), 200)
    assert ok(api.get("/exposures", OPS, params={"ecosystem": "plain"}))["exposures"] == api.exposures_all()


@pytest.mark.parametrize("cut", [0.5, 0.999])
def test_truncated_stage1_export_is_refused(api, cut):
    """§13 (continues): "An import of a document the service did not produce is 422 validation_failed and changes
    nothing" - a stage-1 export cut short is not a document the stage-1 service produced."""
    fx = _load("s1_small.json")
    ok(api.release("keep", "1.0", 3, eco="heron"))
    before = (api.exposures_all(), api.summary(), api.get("/_test/export").status_code)
    doc = fx["export"].encode()
    err(api.call("POST", "/_test/import", None, raw=doc[: int(len(doc) * cut)], key=None), 422, "validation_failed")
    assert (api.exposures_all(), api.summary(), api.get("/_test/export").status_code) == before
    err(api.release("keep", "1.0.0", 3, eco="heron"), 409, "already_released")


def _model_from(fx):
    """The oracle rebuilt from the successful keyed requests of a stage-1 fixture (every package plain)."""
    m = Model(fx["world"])
    for c in fx["calls"]:
        if c["status"] not in (200, 201):
            continue
        b, p = c["body"], c["path"]
        if p == "/releases":
            m.release(b["package"], b["version"], b["day"])
        elif p == "/advisories":
            m.advisory(b["advisory_id"], b["package"], b["ranges"], b["severity"], b["day"], b["likelihood"])
        elif p.endswith("/exploited"):
            m.exploited(p.split("/")[2], b["day"])
        elif p.endswith("/scans"):
            m.scan(p.split("/")[2], {e["package"]: e["version"] for e in b["packages"]}, b["day"])
        elif p.endswith("/changes"):
            m.change(p.split("/")[2], b["day"], **{k: v for k, v in b.items() if k != "day"})
        else:
            m._touch(b["day"])
    return m


def test_import_random_stage1_export_then_continue(raw_api):
    """A random stage-1 quarter (260 requests): reads equal, every completed response replays exactly, then the
    quarter continues in four ecosystems with yanks and freezes and is checked against the oracle."""
    api = raw_api
    fx = _load("s1_random.json")
    api.reset(world())
    _import(api, fx["export"])
    _check_reads(api, fx)
    for team, page in fx["observe"]["team_exposures"].items():
        tok = [t["token"] for t in fx["world"]["teams"] if t["team_id"] == team][0]
        assert ok(api.get("/exposures", tok, params={"limit": 500})) == _plain(page)
    _replay(api, fx)
    m = _model_from(fx)
    assert api.exposures_all() == m.exposures() and api.summary() == m.summary()
    rng = random.Random(21)
    day = m.day
    deps = sorted(m.deps)
    vers = {"plain": ["0.0.0", "3.0.0", "3.1.0"], "wren": ["1.0.0-a", "1.0.0", "2.0.0"],
            "heron": ["1.0", "1.1", "2.0"], "crane": ["1.0", "1.0-1", "1:0"]}
    for e in vers:
        for v in vers[e]:
            name = "pa" if e != "plain" else "zz"
            ok(api.release(name, v, day, eco=e), 201)
            m.release((e, name) if e != "plain" else name, v, day)
    for i, e in enumerate(vers):
        pk = (e, "pa") if e != "plain" else "zz"
        ok(api.advisory("N%d" % i, pk if e == "plain" else "pa", [R(None, vers[e][2])], 90, day, eco=e), 201)
        m.advisory("N%d" % i, pk, [R(None, vers[e][2])], 90, day)
    for d in deps:
        runs = dict(m.runs[d])
        for e in vers:
            if rng.random() < 0.7:
                runs[(e, "pa") if e != "plain" else "zz"] = vers[e][0]
        ok(api.scan(d, runs, day))
        m.scan(d, runs, day)
    ok(api.yank("pa", "1.1", day, eco="heron"))
    m.yank(("heron", "pa"), "1.1", day)
    ok(api.freeze(deps[0], day + 1, day + 3, day))
    m.freeze(deps[0], day + 1, day + 3, day)
    for k in range(1, 8):
        p = ok(api.plan(day + k, 3), 201)["plan"]
        bad = m.check_plan(day + k, 3, p["upgrades"])
        assert not bad, bad[:5]
    assert api.exposures_all() == m.exposures() and api.summary() == m.summary()


def test_import_full_size_stage1_export(raw_api):
    """The largest stage-1 quarter (§2 sizes: 300 deployments x 30 packages, 3000 releases, 600 advisories x 10
    ranges): import within the 10 s reset/import limit (§2), reads equal with every package plain, kept responses
    replay exactly, a plan on the next day is allowed by the rules and names ecosystem plain."""
    api = raw_api
    fx = _load("s1_full.json.gz")
    api.reset(world())
    took = _import(api, fx["export"])
    assert took <= 10.0, "import took %.1f s" % took
    o = fx["observe"]
    assert api.summary() == o["summary"]
    got = api.exposures_all()
    assert len(got) == len(o["exposures"]) and got == _plain(o["exposures"])
    for d, rec in o["deployments"].items():
        assert ok(api.get("/deployments/" + d, OPS)) == _plain(rec)
    _replay(api, fx)
    err(api.plan(89, 5), 409, "already_planned")
    t0 = time.perf_counter()
    p = ok(api.plan(90, 40), 201)["plan"]
    assert time.perf_counter() - t0 <= 1.0
    assert p["upgrades"] and all(u["ecosystem"] == "plain" for u in p["upgrades"])


# stage-2 export round trip ------------------------------------------------------------------------------------------
def _build2(api):
    keyed = []

    def k(name, r):
        keyed.append((name, r.status_code, r.json()))
        return r
    for e, vs in (("heron", ("1.0", "2.0", "2.1")), ("crane", ("1.0", "2.0")), ("wren", ("1.0.0", "2.0.0+b"))):
        for v in vs:
            ok(api.release("libz", v, 0, eco=e))
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 0))
    ok(api.advisory("AH", "libz", [R(None, "2.0")], 95, 1, eco="heron"))
    ok(api.advisory("AC", "libz", [R(None, "2.0")], 60, 1, eco="crane"))
    ok(api.advisory("AW", "libz", [R(None, "2.0.0")], 30, 1, eco="wren"))
    ok(api.advisory("AP", "libz", [R(None, "2.0.0")], 80, 1))
    ok(api.scan("d1", {("heron", "libz"): "1.0", ("crane", "libz"): "1.0", "libz": "1.0.0"}, 2))
    ok(api.scan("d2", {("heron", "libz"): "1.0.0", ("wren", "libz"): "1.0.0+x"}, 2))
    ok(api.scan("d3", {("crane", "libz"): "0:1.0-0"}, 2))
    k("yank", api.yank("libz", "2.0.0", 3, eco="crane", key="y-k"))
    k("yank-refused", api.yank("libz", "2.00", 3, eco="crane", key="y-k2"))
    k("freeze", api.freeze("d2", 4, 6, 3, key="f-k"))
    k("freeze-404", api.freeze("d3", 4, 6, 3, token="team1-tok", key="f-k2"))
    k("plan", api.plan(3, 2, key="p-k"))
    return keyed


def _observe2(api):
    return (api.exposures_all(), api.summary(), api.exposures_all(ecosystem="heron"),
            [ok(api.get("/deployments/" + d, OPS)) for d in ("d1", "d2", "d3")],
            [ok(api.get("/advisories/" + a, OPS)) for a in ("AH", "AC", "AW", "AP")])


def test_stage2_export_import_roundtrip(api):
    """§13 "After an import, the service behaves as the exporting one would have", with ecosystems, versions written
    differently, yanks, freezes and their remembered refusals."""
    keyed = _build2(api)
    doc = api.get("/_test/export").content
    obs = _observe2(api)
    api.reset(world())
    assert api.call("POST", "/_test/import", None, raw=doc, key=None).status_code == 204
    assert _observe2(api) == obs
    replays = {"yank": lambda: api.yank("libz", "2.0.0", 3, eco="crane", key="y-k"),
               "yank-refused": lambda: api.yank("libz", "2.00", 3, eco="crane", key="y-k2"),
               "freeze": lambda: api.freeze("d2", 4, 6, 3, key="f-k"),
               "freeze-404": lambda: api.freeze("d3", 4, 6, 3, token="team1-tok", key="f-k2"),
               "plan": lambda: api.plan(3, 2, key="p-k")}
    for name, st, body in keyed:
        r = replays[name]()
        assert (r.status_code, r.json()) == (st, body), name
    err(api.yank("libz", "2.0", 4, eco="crane"), 409, "already_yanked")
    err(api.release("libz", "2.0.0", 4, eco="heron"), 409, "already_released")
    err(api.release("x", "1.0", 2, eco="heron"), 409, "stale_time")
    # the freeze holds on days 4..6 for d2, the yank keeps crane libz 2.0 out of every plan
    for day in (4, 5, 6, 7):
        p = ok(api.plan(day, 10), 201)["plan"]
        for u in p["upgrades"]:
            assert not (u["ecosystem"] == "crane" and u["version"] in ("2.0", "2.00")), u
            assert not (u["deployment_id"] == "d2" and day <= 6), u
