"""Stage-3 "Upgrades": "POST /_test/import also accepts a document exported by the stage-2 service. Its releases require
nothing, every package keeps its ecosystem, and the quarter continues from where the export left it. A response
completed before the export is repeated exactly as it was. After such an import, as_of must also be at least the
highest day the document records; earlier is 422 validation_failed."
Fixtures were exported by the accepted stage-2 service (05f0c74) with fixtures/gen_s2_fixtures.py; each holds the
world, the keyed requests with their responses, the export and the reads answered at export time."""
import gzip
import json
import os
import random
import time

import pytest

from lib import FEED, OPS, Model, err, ok, pkey, world

HERE = os.path.dirname(os.path.abspath(__file__))
R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


def _load(name):
    p = os.path.join(HERE, "fixtures", name)
    if name.endswith(".gz"):
        with gzip.open(p, "rt") as f:
            return json.load(f)
    with open(p) as f:
        return json.load(f)


def _s3(rec):
    """A stage-2 record as stage 3 shows it: an exposure gains via; its releases require nothing, so every package
    a deployment runs is top-level and via names the exposure's own package."""
    if isinstance(rec, list):
        return [_s3(x) for x in rec]
    if not isinstance(rec, dict):
        return rec
    out = {k: _s3(v) for k, v in rec.items()}
    if "opened_day" in rec:
        out["via"] = [rec["package"]]
    if "opened_day" in rec:
        out["accepted_until"] = None     # stage 4: no acceptances in an old document
    if "published_day" in rec:         # stage 4: its advisories were never amended or withdrawn
        out["amended_day"] = None
        out["withdrawn_day"] = None
    return out


def _import(api, doc_text):
    t0 = time.perf_counter()
    r = api.call("POST", "/_test/import", None, raw=doc_text.encode(), key=None)
    took = time.perf_counter() - t0
    assert r.status_code == 204, (r.status_code, r.text[:300])
    return took


def _check_reads(api, fx):
    o = fx["observe"]
    assert api.exposures_all() == _s3(o["exposures"]), "exposures differ after import of a stage-2 export"
    assert api.summary() == o["summary"]
    for d, rec in o["deployments"].items():
        assert ok(api.get("/deployments/" + d, OPS)) == rec, d
    for a, rec in o["advisories"].items():
        assert ok(api.get("/advisories/" + a, OPS)) == _s3(rec), a


def _current_tokens(fx):
    """{token used in the fixture: the token its caller holds at the export}. Keys are scoped to the caller, not to its
    token (§12); a token replaced by POST /tokens is unknown afterwards (§5), so a repeat goes with the caller's newest."""
    w = fx["world"]
    holder = {t["token"]: ("team", t["team_id"]) for t in w["teams"]}
    for role in ("feed", "scanner", "ops"):
        holder[w[role + "_token"]] = (role, None)
    newest = {v: k for k, v in holder.items()}
    for c in fx["calls"]:
        if c["path"] == "/tokens" and c["status"] == 200:
            b = c["body"]
            if "team_id" in b:
                who = ("team", b["team_id"])
            else:
                who = (b.get("role") or ("feed" if "feed" in b else "scanner"), None)
            holder[b["token"]] = who
            newest[who] = b["token"]
    return {tok: newest[who] for tok, who in holder.items()}


def _replay(api, fx):
    """"A response completed before the export is repeated exactly as it was" (no requires / via in old bodies)."""
    calls = [c for c in fx["calls"] if c["status"] in (200, 201, 404, 409)]
    now = _current_tokens(fx)
    for c in calls:
        r = api.post(c["path"], now.get(c["token"], c["token"]), c["body"], key=c["key"])
        assert (r.status_code, r.json()) == (c["status"], c["response"]), "replay of %s %s" % (c["key"], c["path"])
    return calls


def _highest(fx):
    return fx["observe"]["summary"]["day"]


def _model_from(fx):
    """The oracle rebuilt from the successful keyed requests of a stage-2 fixture."""
    m = Model(fx["world"])
    for c in fx["calls"]:
        b, p = c["body"], c["path"]
        if c["status"] not in (200, 201):
            continue
        pk = pkey(b.get("ecosystem", "plain"), b.get("package"))
        if p == "/releases":
            m.release(pk, b["version"], b["day"])
        elif p == "/advisories":
            m.advisory(b["advisory_id"], pk, b["ranges"], b["severity"], b["day"], b["likelihood"])
        elif p.endswith("/exploited"):
            m.exploited(p.split("/")[2], b["day"])
        elif p.endswith("/scans"):
            m.scan(p.split("/")[2], {pkey(e.get("ecosystem", "plain"), e["package"]): e["version"]
                                     for e in b["packages"]}, b["day"])
        elif p.endswith("/changes"):
            m.change(p.split("/")[2], b["day"], **{k: v for k, v in b.items() if k != "day"})
        elif p == "/yanks":
            m.yank(pk, b["version"], b["day"])
        elif p == "/freezes":
            m.freeze(b["deployment_id"], b["from"], b["until"], b["day"])
        else:
            m._touch(b["day"])
    return m


def test_import_small_stage2_export(api):
    """Reads equal the stage-2 reads with via added; every completed response (successes and refusals, yanks and
    freezes included) replays exactly; ecosystems, yanks, freezes, tokens and the highest day carry over."""
    fx = _load("s2_small.json")
    ok(api.release("junk", "1.0", 0, eco="crane"))
    _import(api, fx["export"])
    _check_reads(api, fx)
    calls = _replay(api, fx)
    assert len(calls) >= 25
    rel = [c for c in calls if c["path"] == "/releases" and c["status"] == 201][0]
    assert "requires" not in rel["response"]["release"]          # the old answer, repeated as it was
    err(api.release("x", "1.0.0", _highest(fx) - 1), 409, "stale_time")
    err(api.release("libz", "2.0.0", _highest(fx), eco="heron"), 409, "already_released")
    err(api.yank("libz", "2.0", _highest(fx), eco="crane"), 409, "already_yanked")
    err(api.get("/deployments/d1", "team1-tok"), 401, "unauthenticated")
    ok(api.get("/deployments/d1", "t1-new"))
    err(api.get("/advisories/junk", OPS), 404, "not_found")


def test_stage2_import_as_of_floor(api):
    """"After such an import, as_of must also be at least the highest day the document records; earlier is
    422 validation_failed." At the floor, the reads show the fleet as imported."""
    fx = _load("s2_small.json")
    _import(api, fx["export"])
    h = _highest(fx)
    for path in ("/exposures", "/summary", "/deployments/d1"):
        for bad in (0, h - 1):
            err(api.get(path, OPS, params={"as_of": bad}), 422, "validation_failed")
        err(api.get(path, OPS, params={"as_of": h + 1}), 422, "validation_failed")
    assert api.exposures_all(as_of=h) == _s3(fx["observe"]["exposures"])
    assert api.summary(as_of=h) == fx["observe"]["summary"]
    assert ok(api.get("/deployments/d2", OPS, params={"as_of": h})) == fx["observe"]["deployments"]["d2"]
    # the quarter goes on: a later day can be read back, the floor stays
    ok(api.release("libz", "3.0", h + 2, eco="heron"))
    ok(api.scan("d1", {("heron", "libz"): "3.0"}, h + 2))
    assert api.exposures_all(as_of=h) == _s3(fx["observe"]["exposures"])
    s = api.summary(as_of=h + 1)
    assert s["day"] == h + 1 and s["open_exposures"] == fx["observe"]["summary"]["open_exposures"]
    assert not [e for e in api.exposures_all(as_of=h + 2) if e["deployment_id"] == "d1"]
    err(api.get("/summary", OPS, params={"as_of": h - 1}), 422, "validation_failed")
    api.reset(world())                                       # a reset removes the floor (P6)
    ok(api.release("libz", "1.0.0", 0))
    assert api.summary(as_of=0)["day"] == 0


def test_stage2_import_then_requires(api):
    """Imported releases require nothing; a release published after the import may carry requires, and the rules
    of stage 3 apply to the quarter that continues (via, rule 3)."""
    fx = _load("s2_small.json")
    _import(api, fx["export"])
    h = _highest(fx)
    # heron libz 2.1 was imported (requires nothing); a new heron app requires libz from 2.1
    j = ok(api.release("app", "1.0", h, eco="heron", requires=[{"package": "libz", "range": R("2.1", None)}]), 201)
    assert j["release"]["requires"] == [{"package": "libz", "range": R("2.1", None)}]
    ok(api.scan("d1", {("heron", "libz"): "1.0", ("heron", "app"): "1.0", ("crane", "libz"): "1.0"}, h))
    ex = {e["advisory_id"]: e for e in api.exposures_all(deployment_id="d1")}
    assert ex["AH"]["via"] == ["app"]
    assert ex["AC"]["via"] == ["libz"]


def test_import_random_stage2_export_then_continue(raw_api):
    """A random stage-2 quarter (300 requests in four ecosystems with yanks, freezes and executed plans): reads equal,
    team reads equal, every completed response replays exactly; then the quarter continues and plans are checked
    against rules 3 and 4."""
    api = raw_api
    fx = _load("s2_random.json")
    api.reset(world())
    _import(api, fx["export"])
    _check_reads(api, fx)
    for team, rows in fx["observe"]["team_exposures"].items():
        tok = [t["token"] for t in fx["world"]["teams"] if t["team_id"] == team][0]
        assert api.exposures_all(token=tok) == _s3(rows)
    _replay(api, fx)
    m = _model_from(fx)
    m.floor = _highest(fx)
    assert api.exposures_all() == m.exposures() and api.summary() == m.summary()
    rng = random.Random(23)
    day = m.day
    for k in range(1, 8):
        d = day + k
        p = ok(api.plan(d, rng.choice([1, 3, 10])), 201)["plan"]
        bad = m.check_plan(d, p["slots"], p["upgrades"])
        assert not bad, bad[:5]
        for dep in sorted({u["deployment_id"] for u in p["upgrades"]}):
            runs = dict(m.runs[dep])
            for u in p["upgrades"]:
                if u["deployment_id"] == dep:
                    runs[pkey(u["ecosystem"], u["package"])] = u["version"]
            ok(api.scan(dep, runs, d))
            m.scan(dep, runs, d)
        assert api.exposures_all() == m.exposures() and api.summary() == m.summary()
    for a in range(m.floor, m.day + 1):
        assert api.exposures_all(as_of=a) == m.exposures(as_of=a), a
        assert api.summary(as_of=a) == m.summary(as_of=a), a


def test_truncated_stage3_export_is_refused(api):
    """§13/R20 with stage 3: a stage-3 export cut short is refused with 422 and nothing changes."""
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("app", "1.0.0", 1, requires=[{"package": "libz", "range": R(None, None)}]))
    doc = api.get("/_test/export").content
    ok(api.release("keep", "1.0.0", 2))
    before = (api.exposures_all(), api.summary())
    for cut in (0.5, 0.97):
        err(api.call("POST", "/_test/import", None, raw=doc[: int(len(doc) * cut)], key=None), 422,
            "validation_failed")
    assert (api.exposures_all(), api.summary()) == before
    err(api.release("keep", "1.0.0", 2), 409, "already_released")


@pytest.mark.parametrize("cut", [0.5, 0.999])
def test_truncated_stage2_export_is_refused(api, cut):
    """§13 (continues): a stage-2 export cut short is not a document the service produced: 422, nothing changes."""
    fx = _load("s2_small.json")
    ok(api.release("keep", "1.0", 3, eco="heron"))
    before = (api.exposures_all(), api.summary())
    doc = fx["export"].encode()
    err(api.call("POST", "/_test/import", None, raw=doc[: int(len(doc) * cut)], key=None), 422, "validation_failed")
    assert (api.exposures_all(), api.summary()) == before
    err(api.release("keep", "1.0.0", 3, eco="heron"), 409, "already_released")


def test_import_full_size_stage2_export(raw_api):
    """The largest stage-2 quarter (§2 sizes in four ecosystems, with yanks and freezes): import within the 10 s
    limit (§2), reads equal with via added, kept responses replay exactly, the next plan within 1 s."""
    api = raw_api
    fx = _load("s2_full.json.gz")
    api.reset(world())
    took = _import(api, fx["export"])
    assert took <= 10.0, "import took %.1f s" % took
    o = fx["observe"]
    assert api.summary() == o["summary"]
    got = api.exposures_all()
    assert len(got) == len(o["exposures"]) and got == _s3(o["exposures"])
    for d, rec in o["deployments"].items():
        assert ok(api.get("/deployments/" + d, OPS)) == rec
    _replay(api, fx)
    h = _highest(fx)
    t0 = time.perf_counter()
    assert api.summary(as_of=h) == o["summary"]
    assert time.perf_counter() - t0 <= 1.0
    t0 = time.perf_counter()
    p = ok(api.plan(h + 1, 40), 201)["plan"]
    assert time.perf_counter() - t0 <= 1.0
    assert p["upgrades"]
    err(api.release("pkg-00", "1.0.0", h + 1), 409, "already_released")
    err(api.post("/releases", FEED, {"package": "pkg-00", "version": "1.0.0", "day": h - 1}), 409, "stale_time")
