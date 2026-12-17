"""Stage-2 "Versions": per-ecosystem grammar, the 64-character limit, order and "the same version".
Expected orders come from the hand-written chains in chains.py, not from the oracle."""
import pytest

from chains import CHAINS, INVALID, VALID_EXTRA
from lib import FEED, OPS, SCAN, err, ok, world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
ECOS = ["plain", "wren", "heron", "crane"]


def _long(eco, n):
    """A text of exactly n characters that is a version of eco by its grammar (n >= 10)."""
    if eco == "wren":
        return "1.0.0-" + "a" * (n - 6)
    if eco == "crane":
        return "1." + "a" * (n - 2)
    # heron: epoch, five numbers, a .post number; trim digits until it fits
    parts = ["9" * 9] * 6 + ["9" * 9]
    while True:
        t = "%s!%s.post%s" % (parts[0], ".".join(parts[1:6]), parts[6])
        if len(t) <= n:
            break
        i = max(range(7), key=lambda j: len(parts[j]))
        parts[i] = parts[i][:-1]
    return t if len(t) == n else None


@pytest.mark.parametrize("eco", ECOS)
def test_valid_versions_accepted(api, eco):
    """Each ecosystem's grammar ("Versions" / plain, wren, heron, crane): valid texts are accepted where a version
    is expected (release, range, scan)."""
    texts = [g[0] for g in CHAINS[eco]] + VALID_EXTRA[eco]
    seen = []
    for i, t in enumerate(texts):
        if t in seen:
            continue
        seen.append(t)
        ok(api.release("p%d" % i, t, 0, eco=eco), 201)
        ok(api.advisory("A%d" % i, "p%d" % i, [R(None, t)], 10, 0, eco=eco), 201)
        ok(api.scan("d1", {(eco, "p%d" % i) if eco != "plain" else "p%d" % i: t}, 0), 200)


@pytest.mark.parametrize("eco", ECOS)
def test_invalid_versions_rejected(api, eco):
    """"Where a version is expected (a release, a range, a scan), text that is not a version of the package's
    ecosystem ... is 422 validation_failed.\""""
    ok(api.release("p", CHAINS[eco][0][0], 0, eco=eco))
    for t in INVALID[eco] + [1, None, ["1.0.0"]]:
        err(api.release("p", t, 0, eco=eco), 422, "validation_failed")
        if t is not None:      # a null bound is a valid open bound
            err(api.advisory("A1", "p", [R(t, None)], 10, 0, eco=eco), 422, "validation_failed")
            err(api.advisory("A1", "p", [R(None, t)], 10, 0, eco=eco), 422, "validation_failed")
        e = {"package": "p", "version": t}
        if eco != "plain":
            e["ecosystem"] = eco
        err(api.post("/deployments/d1/scans", SCAN, {"day": 0, "packages": [e]}), 422, "validation_failed")
    err(api.get("/advisories/A1", OPS), 404, "not_found")
    assert ok(api.get("/deployments/d1", OPS))["deployment"]["last_scan_day"] is None


def test_versions_of_another_ecosystem_rejected(api):
    """"text that is not a version of the package's ecosystem ... is 422" and "A range's bounds are in its advisory's
    ecosystem.\""""
    cases = [("plain", "1.0"), ("plain", "1.0.0-rc.1"), ("wren", "1.0"), ("wren", "1.0.0.post1"),
             ("heron", "1.0.0-rc.1"), ("heron", "1:1.0"), ("crane", "1!1.0"), ("crane", "a.1")]
    for eco, t in cases:
        err(api.release("p", t, 0, eco=eco), 422, "validation_failed")
        err(api.advisory("A1", "p", [R(None, t)], 10, 0, eco=eco), 422, "validation_failed")
    ok(api.advisory("A1", "p", [R(None, "1.0")], 10, 0, eco="heron"), 201)
    ok(api.advisory("A2", "p", [R("1.0-1", "1:0")], 10, 0, eco="crane"), 201)


@pytest.mark.parametrize("eco", ["wren", "heron", "crane"])
def test_longer_than_64_rejected(api, eco):
    """"text that ... is longer than 64 characters, is 422 validation_failed." 64 is allowed, 65 is not (Q3)."""
    t64, t65 = _long(eco, 64), _long(eco, 65)
    assert t64 and t65 and len(t64) == 64 and len(t65) == 65
    ok(api.release("p", t64, 0, eco=eco), 201)
    err(api.release("q", t65, 0, eco=eco), 422, "validation_failed")
    err(api.advisory("A1", "q", [R(None, t65)], 10, 0, eco=eco), 422, "validation_failed")
    ok(api.advisory("A2", "p", [R(None, t64)], 10, 0, eco=eco), 201)
    err(api.scan("d1", {(eco, "q"): t65}, 0), 422, "validation_failed")
    ok(api.scan("d1", {(eco, "p"): t64}, 0), 200)


@pytest.mark.parametrize("eco", ECOS)
def test_same_version_other_text_is_already_released(api, eco):
    """"Two versions are the same version when neither is older than the other, even when they are written
    differently ... every rule about a released version means the same version, not the same text." (Q1)"""
    for g in CHAINS[eco]:
        ok(api.release("p", g[0], 0, eco=eco), 201)
        for t in g[1:]:
            err(api.release("p", t, 0, eco=eco), 409, "already_released")


@pytest.mark.parametrize("eco", ["wren", "heron", "crane"])
def test_range_bounds_same_version_rejected(api, eco):
    """§3 "When both are versions, introduced is older than fixed." in the ecosystem's order (Q1): equal by order
    (other text) or newer is 422."""
    groups = [g for g in CHAINS[eco] if len(g) > 1]
    for g in groups:
        err(api.advisory("A1", "p", [R(g[0], g[1])], 10, 0, eco=eco), 422, "validation_failed")
        err(api.advisory("A1", "p", [R(g[1], g[0])], 10, 0, eco=eco), 422, "validation_failed")
    ch = CHAINS[eco]
    for i in range(len(ch) - 1):
        err(api.advisory("A1", "p", [R(ch[i + 1][0], ch[i][0])], 10, 0, eco=eco), 422, "validation_failed")
        ok(api.advisory("B%d" % i, "p", [R(ch[i][-1], ch[i + 1][0])], 10, 0, eco=eco), 201)
    err(api.get("/advisories/A1", OPS), 404, "not_found")


@pytest.mark.parametrize("eco", ECOS)
def test_order_through_exposures(raw_api, eco):
    """Each ecosystem's comparison rules, seen through §1 rule 2 and §3 ranges: deployment i runs the i-th version
    of a hand-ordered chain; advisory F_k (fixed = version k) exposes exactly i < k, advisory I_k (introduced =
    version k) exactly i >= k. Scans use another spelling of the same version where the chain has one (Q1)."""
    api = raw_api
    ch = CHAINS[eco]
    n = len(ch)
    deps = [{"deployment_id": "d%02d" % i, "team_id": "t1", "criticality": 1, "windows": [0]} for i in range(n)]
    api.reset(world(deps=deps))
    for g in ch:
        ok(api.release("p", g[0], 0, eco=eco), 201)
    for i, g in enumerate(ch):
        ok(api.scan("d%02d" % i, [{"ecosystem": eco, "package": "p", "version": g[-1]}], 0), 200)
    for k, g in enumerate(ch):
        if k > 0:
            ok(api.advisory("F%02d" % k, "p", [R(None, g[0])], 10, 0, eco=eco), 201)
        ok(api.advisory("I%02d" % k, "p", [R(g[-1], None)], 10, 0, eco=eco), 201)
    got = {(e["deployment_id"], e["advisory_id"]) for e in api.exposures_all()}
    exp = {("d%02d" % i, "F%02d" % k) for k in range(1, n) for i in range(n) if i < k} | \
          {("d%02d" % i, "I%02d" % k) for k in range(n) for i in range(n) if i >= k}
    missing, extra = sorted(exp - got), sorted(got - exp)
    assert not missing and not extra, "%s chain %s\nmissing %s\nextra %s" % (
        eco, ch, [(d, a, ch[int(d[1:])][-1], ch[int(a[1:])]) for d, a in missing[:8]],
        [(d, a, ch[int(d[1:])][-1], ch[int(a[1:])]) for d, a in extra[:8]])
    # each exposure's version is the text the scan wrote
    for e in api.exposures_all():
        assert e["version"] == ch[int(e["deployment_id"][1:])][-1]
        assert e["ecosystem"] == eco


def test_records_keep_text_as_written(api):
    """"Records keep a version as the request that gave it wrote it: a release as released, ranges as published, a
    deployment's packages and an exposure's version as the latest scan wrote them\" (Q2)."""
    j = ok(api.release("p", "1.010", 0, eco="crane"), 201)
    assert j["release"]["version"] == "1.010"
    ok(api.release("p", "2.0.0", 0, eco="heron"))
    rng = [R("0:1.0~rc1", "1.11-0")]
    assert ok(api.advisory("A1", "p", rng, 50, 0, eco="crane"))["advisory"]["ranges"] == rng
    assert ok(api.get("/advisories/A1", OPS))["advisory"]["ranges"] == rng
    rng2 = [R("1.0.0.0", "2.0.0.0.0")]
    ok(api.advisory("A2", "p", rng2, 50, 0, eco="heron"))
    j = ok(api.scan("d1", {("crane", "p"): "1.10", ("heron", "p"): "2"}, 1), 200)   # same versions, other text
    assert [x["version"] for x in j["deployment"]["packages"]] == ["1.10", "2"]
    ex = api.exposures_all()
    assert [(e["advisory_id"], e["version"]) for e in ex] == [("A1", "1.10")]
    assert ok(api.get("/advisories/A2", OPS))["advisory"]["ranges"] == rng2


def test_respelled_scan_keeps_exposure(api):
    """Q2: "A scan that changes only the spelling of the same version keeps the same exposure (opened_day, fix_by
    unchanged); packages[].version and the exposure's version show the latest scan's text.\""""
    ok(api.release("p", "1.0.0+a", 0, eco="wren"))
    ok(api.advisory("A1", "p", [R(None, "2.0.0")], 80, 1, eco="wren"))
    ok(api.scan("d1", {("wren", "p"): "1.0.0+a"}, 2))
    ok(api.scan("d1", {("wren", "p"): "1.0.0+zzz"}, 5))
    ex = api.exposures_all()
    assert len(ex) == 1 and ex[0]["opened_day"] == 2 and ex[0]["fix_by"] == 32 and ex[0]["version"] == "1.0.0+zzz"
    d = ok(api.get("/deployments/d1", OPS))["deployment"]
    assert d["packages"] == [{"ecosystem": "wren", "package": "p", "version": "1.0.0+zzz"}]
