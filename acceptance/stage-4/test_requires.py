"""Stage 3 "Requirements", "Top-level packages" and "Plans" (rule 3's third sentence, rule 4 replaced).
Rulings P1 (edges are listed requirements), P2 (rule 3 on unrun packages), P3 (rule 4 sets), P8, P9, P11."""
import random

import pytest

from lib import FEED, OPS, Model, err, ok, world

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
Q = lambda p, i=None, f=None: {"package": p, "range": R(i, f)}  # noqa: E731
ALLW = [0, 1, 2, 3, 4, 5, 6]


def _pk(e, n):
    return (e, n) if e != "plain" else n


class W:
    """Drive the service and the oracle together."""

    def __init__(self, api, deps):
        self.api = api
        w = world(deps=deps)
        api.reset(w)
        self.m = Model(w)

    def release(self, e, p, v, day, requires=None):
        j = ok(self.api.release(p, v, day, eco=e, requires=requires), 201)
        assert j["release"]["requires"] == (requires or [])
        self.m.release(_pk(e, p), v, day, requires=requires)

    def advisory(self, aid, e, p, rg, sev, day):
        ok(self.api.advisory(aid, p, rg, sev, day, eco=e), 201)
        self.m.advisory(aid, _pk(e, p), rg, sev, day)

    def scan(self, d, runs, day):
        ok(self.api.scan(d, runs, day), 200)
        self.m.scan(d, runs, day)

    def yank(self, e, p, v, day):
        ok(self.api.yank(p, v, day, eco=e), 200)
        self.m.yank(_pk(e, p), v, day)

    def freeze(self, d, f, u, day):
        ok(self.api.freeze(d, f, u, day), 201)
        self.m.freeze(d, f, u, day)

    def plan(self, day, slots):
        p = ok(self.api.plan(day, slots), 201)["plan"]
        bad = self.m.check_plan(day, slots, p["upgrades"])
        assert not bad, "\n".join(bad[:10])
        return p["upgrades"]

    def same(self):
        assert self.api.exposures_all() == self.m.exposures()
        assert self.api.summary() == self.m.summary()


def _ups(ups):
    return sorted((u["deployment_id"], u["ecosystem"], u["package"], u["version"]) for u in ups)


def _deps(n, windows=ALLW):
    return [{"deployment_id": "d%d" % i, "team_id": "t1", "criticality": 2, "windows": windows} for i in range(1, n + 1)]


# --- release records ------------------------------------------------------------------------------------------------

def test_release_record_shows_requires(api):
    """"The release record always shows `requires`, `[]` when there is none." Entries are echoed in request order with
    bounds as written (P8). "The package it names need not have a release yet." """
    j = ok(api.release("solo", "1.0.0", 0), 201)
    assert j["release"]["requires"] == []
    j = ok(api.release("solo", "1.1.0", 0, requires=[]), 201)
    assert j["release"]["requires"] == []
    req = [Q("zeta", "1.0.0", "2.0.0"), Q("alpha", None, "3.0.0"), Q("never-released", "0.1.0", None)]
    j = ok(api.release("app", "1.0.0", 0, requires=req), 201)
    assert j["release"] == {"ecosystem": "plain", "package": "app", "version": "1.0.0", "day": 0, "requires": req}
    wreq = [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]
    j = ok(api.post("/releases", FEED, {"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3,
                                        "requires": wreq}), 201)
    assert j["release"]["requires"] == wreq and j["release"]["ecosystem"] == "wren"
    # heron bounds as written (not normalised)
    hreq = [Q("libz", "1.0.post1", "2!0")]
    j = ok(api.release("app", "1.0", 3, eco="heron", requires=hreq), 201)
    assert j["release"]["requires"] == hreq
    edge = [Q("b" * 64, "1.0.0-" + "a" * 58)]
    j = ok(api.release("app", "3.0.0", 3, eco="wren", requires=edge), 201)
    assert j["release"]["requires"] == edge
    j = ok(api.release("big", "1.0.0", 3, requires=[Q("p%d" % i, "1.0.0") for i in range(10)]), 201)
    assert len(j["release"]["requires"]) == 10


def test_release_with_requires_replays(api):
    """§4 keyed requests: a release with requires replays exactly; the stored requirements are those of the first."""
    req = [Q("libz", "1.0.0", "2.0.0")]
    r1 = api.release("app", "1.0.0", 0, requires=req, key="k-rel-1")
    r2 = api.release("app", "1.0.0", 0, requires=req, key="k-rel-1")
    assert r1.status_code == r2.status_code == 201 and r1.json() == r2.json()
    err(api.release("app", "1.0.0", 0, requires=[Q("libz", "1.0.0")], key="k-rel-1"), 409, "idempotency_key_reuse")
    # "Releasing the same version again" whatever its requires (§6, same version in any spelling)
    ok(api.release("app", "1.0", 0, eco="heron"))
    err(api.release("app", "1.0.0", 0, eco="heron", requires=[Q("x")]), 409, "already_released")
    # a 422 is not remembered under its key (§12 / R4)
    err(api.release("svc", "1.0.0", 0, requires=[Q("svc")], key="k-bad"), 422, "validation_failed")
    j = ok(api.release("svc", "1.0.0", 0, requires=[Q("libz")], key="k-bad"), 201)
    assert j["release"]["requires"] == [Q("libz")]


BAD_REQUIRES = [
    ("eleven", "plain", "app", "1.0.0", [Q("p%d" % i) for i in range(11)]),
    ("self", "plain", "app", "1.0.0", [Q("app", "1.0.0")]),
    ("duplicate", "plain", "app", "1.0.0", [Q("libz", "1.0.0"), Q("libz", "2.0.0")]),
    ("null", "plain", "app", "1.0.0", None),
    ("object", "plain", "app", "1.0.0", {"package": "libz", "range": R(None, None)}),
    ("string", "plain", "app", "1.0.0", "libz"),
    ("entry-not-object", "plain", "app", "1.0.0", ["libz"]),
    ("no-package", "plain", "app", "1.0.0", [{"range": R(None, None)}]),
    ("no-range", "plain", "app", "1.0.0", [{"package": "libz"}]),
    ("bad-name", "plain", "app", "1.0.0", [Q("Libz!")]),
    ("empty-name", "plain", "app", "1.0.0", [Q("")]),
    ("name-not-string", "plain", "app", "1.0.0", [{"package": 7, "range": R(None, None)}]),
    ("range-null", "plain", "app", "1.0.0", [{"package": "libz", "range": None}]),
    ("range-list", "plain", "app", "1.0.0", [{"package": "libz", "range": [R(None, None)]}]),
    ("bound-not-plain", "plain", "app", "1.0.0", [Q("libz", "1.0")]),
    ("bound-wren-pre-in-plain", "plain", "app", "1.0.0", [Q("libz", None, "1.0.0-rc.1")]),
    ("not-increasing", "plain", "app", "1.0.0", [Q("libz", "2.0.0", "1.0.0")]),
    ("equal-bounds", "plain", "app", "1.0.0", [Q("libz", "1.0.0", "1.0.0")]),
    ("heron-equal-bounds", "heron", "app", "1.0", [Q("libz", "1.0", "1.0.0")]),
    ("crane-not-increasing", "crane", "app", "1.0", [Q("libz", "1:0.1", "2.0")]),
    ("heron-bad-bound", "heron", "app", "1.0", [Q("libz", "1.0-x")]),
    ("wren-not-semver", "wren", "app", "1.0.0", [Q("libz", "1.0")]),
    ("crane-bad-bound", "crane", "app", "1.0", [Q("libz", None, "a:b")]),
    ("name-65", "plain", "app", "1.0.0", [Q("a" * 65)]),
    ("range-missing-fixed", "plain", "app", "1.0.0", [{"package": "libz", "range": {"introduced": None}}]),
    ("range-extra-key", "plain", "app", "1.0.0", [{"package": "libz", "range": dict(R(None, None), x=None)}]),
    ("bound-65", "wren", "app", "1.0.0", [Q("libz", "1.0.0-" + "a" * 59)]),
    ("number", "plain", "app", "1.0.0", 7),
    # P8 corrected: §4 "an object inside it, with a field that is not named for it is 422"
    ("entry-ecosystem-key", "wren", "app", "1.0.0", [dict(Q("libz"), ecosystem="wren")]),
    ("entry-version-key", "plain", "app", "1.0.0", [dict(Q("libz"), version="1.0.0")]),
    ("entry-extra-key", "plain", "app", "1.0.0", [dict(Q("libz"), x=1)]),
]


@pytest.mark.parametrize("case", BAD_REQUIRES, ids=[c[0] for c in BAD_REQUIRES])
def test_bad_requires_is_422(api, case):
    """"a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its
    versions" ... "A requirement names a package other than the release's own, at most once per release." Ranges
    are as in §3, in the ecosystem's order (P8). The release is not created."""
    _, e, p, v, req = case
    body = {"ecosystem": e, "package": p, "version": v, "day": 0, "requires": req}
    err(api.post("/releases", FEED, body), 422, "validation_failed")
    j = ok(api.release(p, v, 0, eco=e), 201)
    assert j["release"]["requires"] == []


# --- via ------------------------------------------------------------------------------------------------------------

def _via(api, dep):
    return {(e["advisory_id"]): e["via"] for e in api.exposures_all(deployment_id=dep)}


def test_via_shapes(raw_api):
    """"A package a deployment runs is top-level when no other package the deployment runs requires it. Every
    exposure gains `via`: the top-level packages from which the exposure's package can be reached by following
    requirements between packages the deployment runs, including the package itself when it is top-level ...
    in package order, without repeats; the list is empty when no top-level package reaches it." """
    api = raw_api
    w = W(api, _deps(6))
    rel = lambda p, req=None: w.release("plain", p, "1.0.0", 0, req)  # noqa: E731
    rel("libz")
    rel("api", [Q("libz", None, "2.0.0")])
    rel("worker", [Q("libz", None, "2.0.0"), Q("ghost")])          # ghost is never run
    rel("mid", [Q("libz")])
    rel("zeta", [Q("mid")])
    rel("alpha", [Q("mid"), Q("libz")])
    rel("cy1", [Q("cy2")])
    rel("cy2", [Q("cy1"), Q("libz")])
    rel("cy3", [Q("cy1")])
    rel("far", [Q("libz", "5.0.0")])                                  # listed but does not hold (P1)
    w.advisory("AL", "plain", "libz", [R(None, "2.0.0")], 50, 1)
    w.advisory("AM", "plain", "mid", [R(None, "2.0.0")], 50, 1)
    w.advisory("AC", "plain", "cy1", [R(None, "2.0.0")], 50, 1)
    w.advisory("AL2", "plain", "libz", [R("0.5.0", "1.5.0")], 20, 1)
    v = "1.0.0"
    # d1: libz alone: top-level itself
    w.scan("d1", {"libz": v}, 2)
    # d2: two clients; the worker's requirement on an unrun package adds nothing
    w.scan("d2", {"libz": v, "api": v, "worker": v}, 2)
    # d3: chains and a diamond, repeats removed, package order
    w.scan("d3", {"libz": v, "mid": v, "zeta": v, "alpha": v, "api": v}, 2)
    # d4: a cycle that nothing outside reaches: no top-level package at all
    w.scan("d4", {"libz": v, "cy1": v, "cy2": v}, 2)
    # d5: the same cycle reached from a top-level package
    w.scan("d5", {"libz": v, "cy1": v, "cy2": v, "cy3": v}, 2)
    # d6: a requirement whose range does not hold is still an edge (P1)
    w.scan("d6", {"libz": v, "far": v}, 2)
    assert _via(api, "d1") == {"AL": ["libz"], "AL2": ["libz"]}
    assert _via(api, "d2") == {"AL": ["api", "worker"], "AL2": ["api", "worker"]}
    assert _via(api, "d3") == {"AL": ["alpha", "api", "zeta"], "AL2": ["alpha", "api", "zeta"], "AM": ["alpha", "zeta"]}
    assert _via(api, "d4") == {"AL": [], "AL2": [], "AC": []}
    assert _via(api, "d5") == {"AL": ["cy3"], "AL2": ["cy3"], "AC": ["cy3"]}
    assert _via(api, "d6") == {"AL": ["far"], "AL2": ["far"]}
    w.scan("d5", {"libz": v, "cy1": v, "cy2": v}, 3)                             # T2: top-level c removed
    assert _via(api, "d5") == {"AL": [], "AL2": [], "AC": []}
    w.same()


def test_via_stays_within_an_ecosystem(raw_api):
    """"each naming another package of the same ecosystem": a wren app's requirement on libz is an edge to wren libz,
    never to plain or heron libz, which stay top-level."""
    api = raw_api
    w = W(api, _deps(1))
    w.release("wren", "libz", "1.0.0", 0)
    w.release("plain", "libz", "1.0.0", 0)
    w.release("heron", "libz", "1.0", 0)
    w.release("wren", "app", "1.0.0", 0, [Q("libz", "1.0.0")])
    for e in ("wren", "plain", "heron"):
        w.advisory("A-" + e, e, "libz", [R(None, "2.0")] if e == "heron" else [R(None, "2.0.0")], 50, 1)
    w.scan("d1", {("wren", "libz"): "1.0.0", "libz": "1.0.0", ("heron", "libz"): "1.0", ("wren", "app"): "1.0.0"}, 2)
    assert _via(api, "d1") == {"A-wren": ["app"], "A-plain": ["libz"], "A-heron": ["libz"]}
    w.same()


def test_via_follows_the_running_version_and_scans(raw_api):
    """"A package requires another on a deployment when the release of the version the deployment runs lists it"
    (matched by version order, Q1/P11); a scan that changes only via keeps the exposure: opened_day and fix_by
    unchanged (P11). A scan of a version never released is 409 unknown_release (stage-1 §8)."""
    api = raw_api
    w = W(api, _deps(1))
    w.release("heron", "libz", "1.0", 0)
    w.release("heron", "app", "1.0", 0)                                  # requires nothing
    w.release("heron", "app", "2.0", 0, [Q("libz", "1.0")])
    w.advisory("AH", "heron", "libz", [R(None, "2.0")], 95, 1)
    w.scan("d1", {("heron", "libz"): "1.0", ("heron", "app"): "1.0"}, 1)
    before = api.exposures_all()[0]
    assert before["via"] == ["libz"]
    w.scan("d1", {("heron", "libz"): "1.0.0", ("heron", "app"): "2.0.0"}, 3)     # same versions, other spelling
    after = api.exposures_all()[0]
    assert after["via"] == ["app"]
    assert (after["opened_day"], after["fix_by"]) == (before["opened_day"], before["fix_by"])
    assert after["version"] == "1.0.0"
    w.yank("heron", "app", "2.0", 4)                                               # a yank changes no requirement
    assert api.exposures_all()[0]["via"] == ["app"]
    err(api.scan("d1", {("heron", "libz"): "1.0", ("heron", "app"): "3.0"}, 4), 409, "unknown_release")
    assert api.exposures_all()[0]["via"] == ["app"]                             # the refused scan changes nothing
    w.same()


def test_via_with_team_and_ecosystem_filters(raw_api):
    """Every exposure gains via, whoever reads and whichever filter applies (§9 parameters with stage-2 ecosystem)."""
    api = raw_api
    w = W(api, [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": ALLW},
                {"deployment_id": "d3", "team_id": "t2", "criticality": 1, "windows": ALLW}])
    w.release("crane", "libz", "1.0", 0)
    w.release("crane", "svc", "1.0", 0, [Q("libz", "1.0")])
    w.advisory("AC", "crane", "libz", [R(None, "2.0")], 50, 1)
    w.scan("d1", {("crane", "libz"): "1.0", ("crane", "svc"): "1.0"}, 2)
    w.scan("d3", {("crane", "libz"): "1.0"}, 2)
    got = api.exposures_all(token="team1-tok", ecosystem="crane")
    assert [(e["deployment_id"], e["via"]) for e in got] == [("d1", ["svc"])]
    assert [e["via"] for e in api.exposures_all(token="team2-tok")] == [["libz"]]
    assert [e["via"] for e in api.exposures_all(deployment_id="d1", ecosystem="crane")] == [["svc"]]
    w.same()


# --- plans ----------------------------------------------------------------------------------------------------------

def _example(api, slots, e="plain", yank=False):
    w = W(api, _deps(1))
    for v in ("1.0.0", "1.1.0", "2.0.0"):
        w.release(e, "libz", v, 0)
    w.release(e, "api", "1.0.0", 0, [Q("libz", None, "1.1.0")])
    w.release(e, "worker", "1.0.0", 0, [Q("libz", None, "1.1.0")])
    w.release(e, "api", "2.0.0", 0, [Q("libz", "1.1.0", None)])
    w.release(e, "worker", "2.0.0", 0, [Q("libz", "1.1.0", "2.0.0")])
    w.advisory("A1", e, "libz", [R(None, "1.1.0")], 95, 1)
    w.scan("d1", {_pk(e, "libz"): "1.0.0", _pk(e, "api"): "1.0.0", _pk(e, "worker"): "1.0.0"}, 1)
    assert _via(api, "d1") == {"A1": ["api", "worker"]}
    if yank:
        w.yank(e, "libz", "1.1.0", 1)
    return w, w.plan(2, slots)


@pytest.mark.parametrize("e", ["plain", "wren", "heron", "crane"])
def test_worked_example_three_slots(raw_api, e):
    """The stage-3 example: with three slots, "moving both clients to 2.0.0 and libz to 1.1.0 together closes the
    exposure, so rule 4 requires a plan that takes fewer than three slots to close it. Moving to the also released
    libz 2.0.0 would break the worker's requirement." Three different packages take three slots in every ecosystem."""
    w, ups = _example(raw_api, 3, e)
    assert _ups(ups) == [("d1", e, "api", "2.0.0"), ("d1", e, "libz", "1.1.0"), ("d1", e, "worker", "2.0.0")]


def test_worked_example_yanked_fix(raw_api):
    """T3: with libz 1.1.0 yanked, the only fix left (libz 2.0.0) breaks the worker's requirement: no plan closes."""
    w, ups = _example(raw_api, 5, yank=True)
    assert ups == []


@pytest.mark.parametrize("slots", [1, 2])
def test_worked_example_two_slots(raw_api, slots):
    """"With two slots no set fits, and the exposure may stay open": libz alone breaks the clients' requirements on it,
    a client alone breaks its own requirement, so no upgrade is allowed at all."""
    w, ups = _example(raw_api, slots)
    assert ups == []


def test_worked_example_ten_slots(raw_api):
    """With more slots than needed the plan still closes the exposure with versions rule 3 allows (oracle)."""
    w, ups = _example(raw_api, 10)
    assert ("d1", "plain", "libz", "1.1.0") in _ups(ups)


def test_requirement_on_unrun_package_blocks(raw_api):
    """Rule 3: "every requirement of an upgraded package holds" — a requirement naming a package the deployment does
    not run cannot hold (P2), so no plan moves to that release; an older fix without it is taken."""
    api = raw_api
    w = W(api, _deps(1))
    w.release("plain", "app", "1.0.0", 0)
    w.release("plain", "app", "3.0.0", 0, [Q("helper")])
    w.advisory("A1", "plain", "app", [R(None, "2.0.0")], 95, 1)
    w.scan("d1", {"app": "1.0.0"}, 1)
    assert w.plan(1, 5) == []
    w.release("plain", "app", "2.5.0", 2)
    assert _ups(w.plan(2, 5)) == [("d1", "plain", "app", "2.5.0")]


def test_requirement_on_upgraded_package(raw_api):
    """Rule 3: "and so does every requirement on an upgraded package" — another package's requirement on the upgraded
    one must hold after the upgrade; with a release of the requirer that allows it, both move together."""
    api = raw_api
    w = W(api, _deps(1))
    w.release("plain", "a", "1.0.0", 0)
    w.release("plain", "a", "2.0.0", 0)
    w.release("plain", "b", "1.0.0", 0, [Q("a", None, "2.0.0")])
    w.advisory("A1", "plain", "a", [R(None, "2.0.0")], 95, 1)
    w.scan("d1", {"a": "1.0.0", "b": "1.0.0"}, 1)
    assert w.plan(1, 5) == []
    w.release("plain", "b", "2.0.0", 2, [Q("a", "2.0.0")])
    assert w.plan(2, 1) == []
    assert _ups(w.plan(3, 2)) == [("d1", "plain", "a", "2.0.0"), ("d1", "plain", "b", "2.0.0")]


def test_broken_requirement_elsewhere_does_not_block(raw_api):
    """P2: a requirement that is neither of nor on an upgraded package is not checked, even when it does not hold."""
    api = raw_api
    w = W(api, _deps(1))
    w.release("plain", "a", "1.0.0", 0)
    w.release("plain", "a", "2.0.0", 0)
    w.release("plain", "c", "1.0.0", 0, [Q("d", "5.0.0")])
    w.release("plain", "d", "1.0.0", 0)
    w.advisory("A1", "plain", "a", [R(None, "2.0.0")], 95, 1)
    w.scan("d1", {"a": "1.0.0", "c": "1.0.0", "d": "1.0.0"}, 1)
    assert _ups(w.plan(1, 1)) == [("d1", "plain", "a", "2.0.0")]


def test_set_must_repair_a_broken_requirement_it_touches(raw_api):
    """P2: a requirement already broken before the plan must hold after it when it is of an upgraded package."""
    api = raw_api
    w = W(api, _deps(1))
    w.release("plain", "a", "1.0.0", 0)
    w.release("plain", "a", "2.0.0", 0, [Q("d", "2.0.0")])
    w.release("plain", "d", "1.0.0", 0)
    w.release("plain", "d", "2.0.0", 0)
    w.advisory("A1", "plain", "a", [R(None, "2.0.0")], 95, 1)
    w.scan("d1", {"a": "1.0.0", "d": "1.0.0"}, 1)
    assert _ups(w.plan(1, 1)) in ([], [("d1", "plain", "d", "2.0.0")])      # d alone is allowed, closes nothing
    assert _ups(w.plan(2, 2)) == [("d1", "plain", "a", "2.0.0"), ("d1", "plain", "d", "2.0.0")]


def test_rule4_shared_slots_with_requirements(raw_api):
    """Rule 4 with shared slots (stage-2 Plans, P3): a version already chosen elsewhere costs no slot, so the set
    {wren lib 2.0.0, wren app 2.0.0} on d2 costs one slot next to lib 2.0.0 on d1."""
    api = raw_api
    w = W(api, _deps(2))
    w.release("wren", "lib", "1.0.0", 0)
    w.release("wren", "lib", "2.0.0", 0)
    w.release("wren", "app", "1.0.0", 0, [Q("lib", None, "2.0.0")])
    w.release("wren", "app", "2.0.0", 0, [Q("lib", "2.0.0")])
    w.advisory("AW", "wren", "lib", [R(None, "2.0.0")], 95, 1)
    w.scan("d1", {("wren", "lib"): "1.0.0"}, 1)
    w.scan("d2", {("wren", "lib"): "1.0.0", ("wren", "app"): "1.0.0"}, 1)
    assert _ups(w.plan(1, 1)) == [("d1", "wren", "lib", "2.0.0")]
    assert _ups(w.plan(2, 2)) == [("d1", "wren", "lib", "2.0.0"), ("d2", "wren", "app", "2.0.0"),
                                  ("d2", "wren", "lib", "2.0.0")]


def test_rule4_frozen_and_out_of_window_contribute_no_set(raw_api):
    """P3: deployments out of window or frozen on the plan's day contribute no set; yanked versions are never
    candidates, also inside a set."""
    api = raw_api
    w = W(api, [{"deployment_id": "d1", "team_id": "t1", "criticality": 2, "windows": [0]},
                {"deployment_id": "d2", "team_id": "t1", "criticality": 2, "windows": ALLW},
                {"deployment_id": "d3", "team_id": "t1", "criticality": 2, "windows": ALLW}])
    w.release("plain", "a", "1.0.0", 0)
    w.release("plain", "a", "2.0.0", 0, [Q("b", "2.0.0")])
    w.release("plain", "b", "1.0.0", 0)
    w.release("plain", "b", "2.0.0", 0)
    w.release("plain", "b", "3.0.0", 0)
    w.advisory("A1", "plain", "a", [R(None, "2.0.0")], 95, 1)
    for d in ("d1", "d2", "d3"):
        w.scan(d, {"a": "1.0.0", "b": "1.0.0"}, 1)
    w.freeze("d2", 2, 2, 1)
    w.yank("plain", "b", "2.0.0", 1)
    ups = w.plan(2, 10)          # day 2: d1 out of window, d2 frozen
    assert _ups(ups) == [("d3", "plain", "a", "2.0.0"), ("d3", "plain", "b", "3.0.0")]


def test_one_day_upgrades_are_checked_together(raw_api):
    """"A deployment's upgrades on one day are carried out at the same time": a requirement between two packages
    upgraded together is checked against both new versions."""
    api = raw_api
    w = W(api, _deps(1))
    w.release("heron", "a", "1.0", 0)
    w.release("heron", "a", "2.0", 0, [Q("b", "2.0", "3.0")])
    w.release("heron", "b", "1.0", 0, [Q("a", None, "2.0")])
    w.release("heron", "b", "2.0", 0, [Q("a", "2.0")])
    w.release("heron", "b", "3.0", 0, [Q("a", "2.0")])
    w.advisory("AA", "heron", "a", [R(None, "2.0")], 95, 1)
    w.advisory("AB", "heron", "b", [R(None, "3.0")], 95, 1)
    w.scan("d1", {("heron", "a"): "1.0", ("heron", "b"): "1.0"}, 1)
    assert _via(api, "d1") == {"AA": ["b"], "AB": ["b"]}
    ups = w.plan(1, 2)
    assert _ups(ups) == [("d1", "heron", "a", "2.0"), ("d1", "heron", "b", "2.0")]


ECOV = {
    "plain": ["1.0.0", "1.1.0", "2.0.0", "3.0.0"],
    "wren": ["1.0.0-rc.1", "1.0.0", "2.0.0", "3.0.0"],
    "heron": ["1.0", "1.0.post1", "2.0", "2!0.1"],
    "crane": ["1.0", "1.0-1", "1.1", "2:0.1"],
}


def _rand_req(rng, e, own, names):
    out = []
    for q in rng.sample([n for n in names if n != own], rng.randint(0, 2)):
        vs = ECOV[e]
        i = rng.randrange(len(vs))
        j = rng.randrange(i + 1, len(vs) + 1)
        out.append(Q(q, rng.choice([None, vs[i]]), vs[j] if j < len(vs) else None))
    return out


@pytest.mark.parametrize("seed", range(8))
def test_random_requirements(raw_api, seed):
    """Random quarters with requirements in four ecosystems, yanks, freezes and executed plans: every plan is checked
    against rules 3 and 4 by exhaustive search (small deployments), every read against the oracle (via included)."""
    rng = random.Random(1000 + seed)
    api = raw_api
    deps = [{"deployment_id": "d%d" % i, "team_id": "t1" if i % 2 else "t2", "criticality": rng.randint(1, 5),
             "windows": sorted(rng.sample(range(7), rng.randint(2, 5)))} for i in range(6)]
    w = W(api, deps)
    e_all = list(ECOV)
    names = ["a", "b", "c"]
    day, nadv, planned = 0, 0, set()
    for e in e_all:
        for n in names:
            for v in rng.sample(ECOV[e], 2):
                if w.m.released_as(_pk(e, n), v) is None:
                    w.release(e, n, v, 0, _rand_req(rng, e, n, names))
    for _ in range(110):
        op = rng.random()
        e = rng.choice(e_all)
        n = rng.choice(names)
        pk = _pk(e, n)
        if op < 0.2:
            v = rng.choice(ECOV[e])
            if w.m.released_as(pk, v) is None:
                w.release(e, n, v, day, _rand_req(rng, e, n, names))
        elif op < 0.3:
            vs = ECOV[e]
            j = rng.randrange(1, len(vs))
            w.advisory("A%d" % nadv, e, n, [R(rng.choice([None, vs[0]]), vs[j])], rng.choice([20, 50, 75, 95]), day)
            nadv += 1
        elif op < 0.5:
            d = rng.choice(deps)["deployment_id"]
            runs = {}
            for q in rng.sample(names, rng.randint(1, 3)):
                ee = rng.choice([e, e, rng.choice(e_all)])
                rel = sorted(w.m.releases.get(_pk(ee, q), ()))
                if rel:
                    runs[_pk(ee, q)] = rng.choice(rel)
            w.scan(d, runs, day)
        elif op < 0.55:
            rel = sorted(w.m.allowed_targets(pk))
            if len(rel) > 1:
                w.yank(e, n, rng.choice(rel), day)
        elif op < 0.6:
            d = rng.choice(deps)["deployment_id"]
            f = day + rng.randint(0, 2)
            w.freeze(d, f, f + rng.randint(0, 2), day)
        elif op < 0.85:
            if day not in planned:
                planned.add(day)
                ups = w.plan(day, rng.choice([1, 1, 2, 3, 4, 8]))
                by = {}
                for u in ups:
                    by.setdefault(u["deployment_id"], {})[_pk(u["ecosystem"], u["package"])] = u["version"]
                for d, us in sorted(by.items()):
                    if rng.random() < 0.8:
                        runs = dict(w.m.runs[d])
                        runs.update(us)
                        w.scan(d, runs, day)
            else:
                err(api.plan(day, 1), 409, "already_planned")
        else:
            day += 1
        if rng.random() < 0.15:
            w.same()
    w.same()
    for d in sorted(w.m.deps):
        assert ok(api.get("/deployments/" + d, OPS))["deployment"] == w.m.deployment_record(d)


def test_requirement_is_on_the_own_ecosystem(raw_api):
    """Obligation 6: "each naming another package of the same ecosystem" — a heron app requiring libz needs heron libz;
    crane libz at any version does not make it hold."""
    api = raw_api
    w = W(api, _deps(1))
    w.release("heron", "app", "1.0", 0)
    w.release("heron", "app", "2.0", 0, [Q("libz", "2.0")])
    w.release("heron", "libz", "1.0", 0)
    w.release("crane", "libz", "3.0", 0)
    w.advisory("AH", "heron", "app", [R(None, "2.0")], 95, 1)
    w.scan("d1", {("heron", "app"): "1.0", ("heron", "libz"): "1.0", ("crane", "libz"): "3.0"}, 1)
    assert w.plan(1, 5) == []
    w.release("heron", "libz", "2.0", 2)
    assert _ups(w.plan(2, 5)) == [("d1", "heron", "app", "2.0"), ("d1", "heron", "libz", "2.0")]
