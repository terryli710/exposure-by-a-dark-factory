"""§13 state transfer."""
import json

import pytest

from lib import FEED, OPS, SCAN, T1, Api, err, ok, world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731


def _build(api):
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "2.0.0", 1))
    ok(api.advisory("A1", "libz", [R(None, "2.0.0")], 95, 2))
    ok(api.scan("d1", {"libz": "1.0.0"}, 3, key="scan-k"))
    ok(api.exploited("A1", 4))
    ok(api.change("d1", 5, criticality=4, windows=[5, 2]))
    ok(api.post("/tokens", OPS, {"team_id": "t1", "token": "t1-new", "day": 5}, key="tok-k"))
    plan = api.plan(5, 2, key="plan-k")
    ok(plan)
    refused = api.release("libz", "1.0.0", 6, key="ref-k")
    err(refused, 409, "already_released")
    ok(api.release("other", "1.0.0", 12))
    return plan, refused


def _observe(api):
    return (api.exposures_all(), api.summary(),
            [ok(api.get("/deployments/" + d, OPS)) for d in ("d1", "d2", "d3")],
            ok(api.get("/advisories/A1", OPS)))


def test_export_import_roundtrip(api):
    """§13 'GET /_test/export returns a JSON document from which POST /_test/import restores the service ...
    After an import, the service behaves as the exporting one would have.'"""
    plan, refused = _build(api)
    r = api.get("/_test/export")
    assert r.status_code == 200
    doc = r.content
    json.loads(doc)
    obs = _observe(api)
    api.reset(world())
    assert api.summary()["day"] == 0
    r = api.call("POST", "/_test/import", None, raw=doc, key=None)
    assert r.status_code == 204, r.text
    assert _observe(api) == obs
    # tokens: rotated team token, old one unknown and still taken
    err(api.get("/deployments/d1", T1), 401, "unauthenticated")
    ok(api.get("/deployments/d1", "t1-new"))
    err(api.post("/tokens", OPS, {"team_id": "t2", "token": T1, "day": 12}), 409, "token_taken")
    # highest day, releases, plans, advisories, exploited
    err(api.release("x", "1.0.0", 11), 409, "stale_time")
    err(api.release("libz", "2.0.0", 12), 409, "already_released")
    err(api.plan(5, 2), 409, "stale_time")
    err(api.advisory("A1", "libz", [R(None, None)], 1, 12), 409, "already_exists")
    err(api.exploited("A1", 12), 409, "already_exploited")
    # completed responses replay
    r = api.plan(5, 2, key="plan-k")
    assert (r.status_code, r.json()) == (plan.status_code, plan.json())
    r = api.release("libz", "1.0.0", 6, key="ref-k")
    assert (r.status_code, r.json()) == (refused.status_code, refused.json())
    err(api.release("libz", "9.0.0", 12, key="ref-k"), 409, "idempotency_key_reuse")
    # continuing works the same: exposure fix_by unchanged, closes on scan
    ok(api.scan("d1", {"libz": "2.0.0"}, 13))
    assert api.exposures_all() == []


def test_export_needs_no_token_and_import_is_repeatable(api):
    """§13 export/import live under /_test/ (no token, §5); importing the same document twice gives the same state."""
    _build(api)
    doc = api.get("/_test/export").content
    obs = _observe(api)
    for _ in range(2):
        assert api.call("POST", "/_test/import", None, raw=doc, key=None).status_code == 204
        assert _observe(api) == obs


@pytest.mark.parametrize("bad", [b"{}", b"[]", b"null", b"\"x\"", b"{nope", b"",
                                 b'{"teams": [], "deployments": []}'])
def test_import_foreign_document(api, bad):
    """§13 'An import of a document the service did not produce is 422 validation_failed and changes nothing.'"""
    _build(api)
    obs = _observe(api)
    err(api.call("POST", "/_test/import", None, raw=bad, key=None), 422, "validation_failed")
    assert _observe(api) == obs


def test_import_reset_document(api):
    """§13: a reset body is not an export document."""
    _build(api)
    obs = _observe(api)
    err(api.post("/_test/import", None, world(), key=None), 422, "validation_failed")
    assert _observe(api) == obs


def test_import_truncated_export(api):
    """§13 a truncated export is not a document the service produced."""
    _build(api)
    doc = api.get("/_test/export").content
    obs = _observe(api)
    err(api.call("POST", "/_test/import", None, raw=doc[: len(doc) // 2], key=None), 422, "validation_failed")
    assert _observe(api) == obs
