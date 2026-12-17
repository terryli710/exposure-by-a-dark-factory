"""Stage-4 "Upgrades": "POST /_test/import also accepts a document exported by the stage-3 service. Its advisories were
never amended or withdrawn, there are no acceptances, and the quarter continues from where the export left it. A response
completed before the export is repeated exactly as it was. After such an import, a scan dated before the highest day the
document records is 409 stale_time, and known must also be at least that day; earlier is 422 validation_failed."
Fixtures were exported by the accepted stage-3 service (c609a23) with fixtures/gen_s3_fixtures.py; each holds the world,
the keyed requests with their responses, the export, the reads answered at export time and the as_of reads of every
day."""
import json
import os
import time

import pytest

from lib import FEED, OPS, err, ok, world
from lib4 import accept, amend, withdraw

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    with open(os.path.join(HERE, "fixtures", name)) as f:
        return json.load(f)


def _s4(rec):
    """A stage-3 record as stage 4 shows it: "Its advisories were never amended or withdrawn, there are no
    acceptances" - an advisory gains amended_day and withdrawn_day null, an exposure accepted_until null."""
    if isinstance(rec, list):
        return [_s4(x) for x in rec]
    if not isinstance(rec, dict):
        return rec
    out = {k: _s4(v) for k, v in rec.items()}
    if "published_day" in rec:
        out.setdefault("amended_day", None)
        out.setdefault("withdrawn_day", None)
    if "opened_day" in rec:
        out.setdefault("accepted_until", None)
    return out


def _import(api, doc_text):
    t0 = time.perf_counter()
    r = api.call("POST", "/_test/import", None, raw=doc_text.encode(), key=None)
    assert r.status_code == 204, (r.status_code, r.text[:300])
    return time.perf_counter() - t0


def _h(fx):
    return fx["observe"]["summary"]["day"]


def _check_reads(api, fx):
    o = fx["observe"]
    assert api.exposures_all() == _s4(o["exposures"]), "exposures differ after import of a stage-3 export"
    assert api.summary() == o["summary"]
    for d, rec in o["deployments"].items():
        assert ok(api.get("/deployments/" + d, OPS)) == rec, d
    for a, rec in o["advisories"].items():
        assert ok(api.get("/advisories/" + a, OPS)) == _s4(rec), a


def _current_tokens(fx):
    w = fx["world"]
    holder = {t["token"]: ("team", t["team_id"]) for t in w["teams"]}
    for role in ("feed", "scanner", "ops"):
        holder[w[role + "_token"]] = (role, None)
    newest = {v: k for k, v in holder.items()}
    for c in fx["calls"]:
        if c["path"] == "/tokens" and c["status"] == 200:
            b = c["body"]
            who = ("team", b["team_id"]) if "team_id" in b else (b.get("role"), None)
            holder[b["token"]] = who
            newest[who] = b["token"]
    return {tok: newest[who] for tok, who in holder.items()}


def _replay(api, fx):
    """"A response completed before the export is repeated exactly as it was" (old advisory bodies without
    amended_day / withdrawn_day)."""
    calls = [c for c in fx["calls"] if c["status"] in (200, 201, 404, 409)]
    now = _current_tokens(fx)
    for c in calls:
        r = api.post(c["path"], now.get(c["token"], c["token"]), c["body"], key=c["key"])
        assert (r.status_code, r.json()) == (c["status"], c["response"]), "replay of %s %s" % (c["key"], c["path"])
    return calls


def _asof_page(api, a, known=None):
    ex, after = [], None
    while True:
        p = {"limit": 500, "as_of": a}
        if known is not None:
            p["known"] = known
        if after:
            p["after"] = after
        j = ok(api.get("/exposures", OPS, params=p))
        ex += j["exposures"]
        if not j["has_more"]:
            return ex
        after = ex[-1]["deployment_id"] + "/" + ex[-1]["advisory_id"]


@pytest.mark.parametrize("name", ["s3_small.json", "s3_random.json"])
def test_import_stage3_export_reads_and_replays(raw_api, name):
    """Reads equal the stage-3 reads with amended_day / withdrawn_day / accepted_until null (team reads too); every
    completed response replays exactly; the as_of reads of every day are those the stage-3 service gave (§13 "After
    an import, the service behaves as the exporting one would have"; reading D5: no as_of floor for a stage-3
    document)."""
    api = raw_api
    fx = _load(name)
    api.reset(world())
    ok(api.release("junk", "1.0", 0, eco="crane"))
    _import(api, fx["export"])
    _check_reads(api, fx)
    for team, rows in fx["observe"]["team_exposures"].items():
        tok = _current_tokens(fx)[[t["token"] for t in fx["world"]["teams"] if t["team_id"] == team][0]]
        assert api.exposures_all(token=tok) == _s4(rows), team
    for a, rd in fx["asof"].items():
        assert _asof_page(api, int(a)) == _s4(rd["exposures"]), "as_of %s" % a
        assert ok(api.get("/summary", OPS, params={"as_of": a})) == rd["summary"], "summary as_of %s" % a
    calls = _replay(api, fx)
    assert len(calls) >= 20
    err(api.get("/advisories/junk", OPS), 404, "not_found")


def test_stage3_import_scan_floor_and_window(api):
    """"After such an import, a scan dated before the highest day the document records is 409 stale_time": one day
    below is 409 even inside the 14-day window; at the highest day it is accepted; later the window of 14 below the
    then-highest day applies (§3 of stage 4) but never below the document's highest day."""
    fx = _load("s3_small.json")
    _import(api, fx["export"])
    h = _h(fx)
    err(api.scan("d3", {("heron", "hz"): "2.0"}, h - 1), 409, "stale_time")
    for d in (0, h - 1):
        err(api.scan("d2", {"libz": "1.0.0"}, d), 409, "stale_time")
    ok(api.release("libz", "1.4.0", h + 5))
    err(api.scan("d2", {"libz": "1.0.0"}, h - 1), 409, "stale_time")     # within 14 of h+5, below the document
    ok(api.scan("d3", {("heron", "hz"): "2.0"}, h))                       # late scan at the floor
    ok(api.release("libz", "1.5.0", h + 20))
    ok(api.scan("d2", {"libz": "1.0.0"}, h + 6))                          # 14 below h+20
    err(api.scan("d2", {"libz": "1.0.0"}, h + 5), 409, "stale_time")      # 15 below
    # other requests keep §3: one day below the highest is stale
    err(api.release("libz", "9.0.0", h + 19), 409, "stale_time")


def test_stage3_import_known_floor(api):
    """"and known must also be at least that day; earlier is 422 validation_failed"; known at the floor is valid and
    every document request counts as accepted before it (ruling S4)."""
    fx = _load("s3_small.json")
    _import(api, fx["export"])
    h = _h(fx)
    for a in (0, h - 2, h - 1):
        err(api.get("/exposures", OPS, params={"as_of": a, "known": h - 1}), 422, "validation_failed")
        err(api.get("/summary", OPS, params={"as_of": a, "known": h - 1}), 422, "validation_failed")
    err(api.get("/exposures", OPS, params={"as_of": 0, "known": 0}), 422, "validation_failed")
    for a in (0, h - 2, h):
        assert _asof_page(api, a, known=h) == _s4(fx["asof"][str(a)]["exposures"]), a
        assert ok(api.get("/summary", OPS, params={"as_of": a, "known": h})) == fx["asof"][str(a)]["summary"], a
    ok(api.release("libz", "1.4.0", h + 3))
    assert _asof_page(api, h - 2, known=h + 1) == _s4(fx["asof"][str(h - 2)]["exposures"])
    err(api.get("/summary", OPS, params={"as_of": 1, "known": h - 1}), 422, "validation_failed")


def test_stage3_import_then_stage4_requests(api):
    """The quarter continues under stage 4: an imported advisory can be amended, flagged and withdrawn; an imported
    exposure can be accepted; an imported exposure's acceptance shows accepted_until."""
    fx = _load("s3_small.json")
    _import(api, fx["export"])
    h = _h(fx)
    ex = {(e["deployment_id"], e["advisory_id"]): e for e in api.exposures_all()}
    assert ("d1", "A1") in ex
    j = ok(accept(api, "d1", "A1", h + 30, h), 201)
    assert j["acceptance"]["until"] == h + 30
    e = [x for x in api.exposures_all() if (x["deployment_id"], x["advisory_id"]) == ("d1", "A1")][0]
    assert e["accepted_until"] == h + 30 and e["overdue"] is False
    a = ok(amend(api, "AH", h, severity=10))["advisory"]
    assert a["amended_day"] == h and a["severity"] == 10 and a["withdrawn_day"] is None
    a = ok(withdraw(api, "AH", h + 1))["advisory"]
    assert a["withdrawn_day"] == h + 1
    assert not [x for x in api.exposures_all() if x["advisory_id"] == "AH"]
    err(api.post("/advisories/A1/exploited", FEED, {"day": h + 1}), 409, "already_exploited")
    err(accept(api, "d3", "A1", h + 5, h + 1), 409, "not_exposed")


@pytest.mark.parametrize("cut", [0.5, 0.999])
def test_truncated_stage3_document_is_refused(api, cut):
    """§13 (R20 continues): a stage-3 export cut short is not a document a service produced: 422, nothing changes."""
    fx = _load("s3_small.json")
    ok(api.release("keep", "1.0", 3, eco="heron"))
    before = (api.exposures_all(), api.summary())
    doc = fx["export"].encode()
    err(api.call("POST", "/_test/import", None, raw=doc[: int(len(doc) * cut)], key=None), 422, "validation_failed")
    assert (api.exposures_all(), api.summary()) == before
    err(api.release("keep", "1.0", 3, eco="heron"), 409, "already_released")


def test_stage4_own_export_import_keeps_stage3_floor(api):
    """A stage-4 export of a service that imported a stage-3 document carries the floors: after export → reset →
    import, a scan below the document's highest day is still 409 and known below it 422 (§13 "behaves as the
    exporting one would have")."""
    fx = _load("s3_small.json")
    _import(api, fx["export"])
    h = _h(fx)
    ok(api.release("libz", "1.4.0", h + 3))
    doc = api.get("/_test/export").content
    api.reset(world())
    assert api.call("POST", "/_test/import", None, raw=doc, key=None).status_code == 204
    err(api.scan("d2", {"libz": "1.0.0"}, h - 1), 409, "stale_time")
    err(api.get("/exposures", OPS, params={"as_of": h - 2, "known": h - 1}), 422, "validation_failed")
    ok(api.scan("d2", {"libz": "1.0.0"}, h))
