"""Stage-2 "Ecosystems": packages in their ecosystem, records carrying it, order, the exposure filter."""
import pytest

from lib import FEED, OPS, SCAN, T1, T2, err, ok

R = lambda i, f: {"introduced": i, "fixed": f}  # noqa: E731
ECOS = ["plain", "wren", "heron", "crane"]
V1 = {"plain": "1.0.0", "wren": "1.0.0", "heron": "1.0", "crane": "1.0"}
V2 = {"plain": "2.0.0", "wren": "2.0.0", "heron": "2.0", "crane": "2.0"}


def test_release_records_carry_ecosystem(api):
    """"A release ... may carry "ecosystem". Without it, the package is in plain." "Every record that names a package
    carries its ecosystem beside it"."""
    assert ok(api.release("libz", "1.0.0", 0), 201) == \
        {"release": {"ecosystem": "plain", "package": "libz", "version": "1.0.0", "day": 0, "requires": []}}
    for e in ECOS:
        assert ok(api.release("liba", V1[e], 0, eco=e), 201) == \
            {"release": {"ecosystem": e, "package": "liba", "version": V1[e], "day": 0, "requires": []}}


@pytest.mark.parametrize("bad", ["npm", "", "Heron", "plain ", " wren", None, 5, True, ["plain"], {"e": 1}])
def test_unknown_ecosystem_rejected_everywhere(api, bad):
    """"Any other value is 422 validation_failed." (release, advisory, scan entry, yank) (Q6)"""
    ok(api.release("libz", "1.0.0", 0))
    b = {"package": "libz", "version": "1.0.0", "day": 1, "ecosystem": bad}
    err(api.post("/releases", FEED, b), 422, "validation_failed")
    b = {"advisory_id": "A1", "package": "libz", "ranges": [R(None, None)], "severity": 5, "likelihood": 1,
         "day": 1, "ecosystem": bad}
    err(api.post("/advisories", FEED, b), 422, "validation_failed")
    b = {"day": 1, "packages": [{"package": "libz", "version": "1.0.0", "ecosystem": bad}]}
    err(api.post("/deployments/d1/scans", SCAN, b), 422, "validation_failed")
    b = {"package": "libz", "version": "1.0.0", "day": 1, "ecosystem": bad}
    err(api.post("/yanks", FEED, b), 422, "validation_failed")
    # nothing was stored
    assert ok(api.get("/deployments/d1", OPS))["deployment"]["packages"] == []
    err(api.get("/advisories/A1", OPS), 404, "not_found")


def test_same_name_in_two_ecosystems_are_two_packages(api):
    """"A package is its ecosystem and its name together: libz in wren and libz in crane are two packages, each with
    its own releases and advisories. A deployment may run both.\""""
    for e in ECOS:
        ok(api.release("libz", V1[e], 0, eco=e), 201)
        ok(api.release("libz", V2[e], 0, eco=e), 201)
    # the crane advisory exposes only crane libz runners
    ok(api.advisory("AC", "libz", [R(None, "2.0")], 95, 1, eco="crane"), 201)
    ok(api.scan("d1", {("wren", "libz"): "1.0.0", ("crane", "libz"): "1.0", "libz": "1.0.0"}, 1), 200)
    ok(api.scan("d2", {("heron", "libz"): "1.0", ("wren", "libz"): "1.0.0"}, 1), 200)
    ex = api.exposures_all()
    assert [(e["deployment_id"], e["advisory_id"], e["ecosystem"], e["package"]) for e in ex] == \
        [("d1", "AC", "crane", "libz")]
    # a plain advisory on libz exposes only the plain runner
    ok(api.advisory("AP", "libz", [R(None, "2.0.0")], 50, 1), 201)
    ex = api.exposures_all()
    assert {(e["deployment_id"], e["advisory_id"], e["ecosystem"]) for e in ex} == \
        {("d1", "AC", "crane"), ("d1", "AP", "plain")}
    # releasing the same name and text in another ecosystem is not already_released
    ok(api.release("libq", "3.0.0", 2, eco="wren"), 201)
    ok(api.release("libq", "3.0.0", 2), 201)
    err(api.release("libq", "3.0.0", 2, eco="wren"), 409, "already_released")
    err(api.release("libq", "3.0.0", 2, eco="plain"), 409, "already_released")


def test_scan_release_must_exist_in_its_ecosystem(api):
    """§8 "A package and version that have not been released is 409 unknown_release." with "Wherever §1-§14 speak of
    a package, they mean a package in its ecosystem.\""""
    ok(api.release("libz", "1.0.0", 0, eco="wren"))
    err(api.scan("d1", {("crane", "libz"): "1.0.0"}, 1), 409, "unknown_release")
    err(api.scan("d1", {"libz": "1.0.0"}, 1), 409, "unknown_release")
    err(api.scan("d1", {("heron", "libz"): "1.0.0"}, 1), 409, "unknown_release")
    assert ok(api.get("/deployments/d1", OPS))["deployment"]["last_scan_day"] is None
    ok(api.scan("d1", {("wren", "libz"): "1.0.0"}, 1), 200)


def test_scan_twice_same_package_in_ecosystem_is_422(api):
    """§8 "A package listed twice is 422 validation_failed." — the same package means the same ecosystem and name;
    the same name in two ecosystems is two packages."""
    ok(api.release("libz", "1.0", 0, eco="heron"))
    err(api.release("libz", "1.0.0", 0, eco="heron"), 409, "already_released")  # same version (Q1)
    ok(api.release("libz", "1.1", 0, eco="heron"))
    ok(api.release("libz", "1.0.0", 0))
    b = {"day": 1, "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.0"},
                                {"ecosystem": "heron", "package": "libz", "version": "1.1"}]}
    err(api.post("/deployments/d1/scans", SCAN, b), 422, "validation_failed")
    b = {"day": 1, "packages": [{"package": "libz", "version": "1.0.0"},
                                {"ecosystem": "plain", "package": "libz", "version": "1.0.0"}]}
    err(api.post("/deployments/d1/scans", SCAN, b), 422, "validation_failed")
    b = {"day": 1, "packages": [{"package": "libz", "version": "1.0.0"},
                                {"ecosystem": "heron", "package": "libz", "version": "1.0"}]}
    ok(api.post("/deployments/d1/scans", SCAN, b), 200)


def test_packages_order_ecosystem_then_name(api):
    """"A deployment's packages are in order of ecosystem name, then package name, each compared as a string\""""
    entries = [("wren", "a"), ("crane", "zz"), ("plain", "b"), ("heron", "m"), ("crane", "a-1"), ("crane", "a1"),
               ("plain", "a"), ("heron", "0x")]
    for e, p in entries:
        ok(api.release(p, V1[e], 0, eco=e))
    body = [{"ecosystem": e, "package": p, "version": V1[e]} for e, p in entries]
    j = ok(api.scan("d1", body, 1), 200)
    exp = sorted(body, key=lambda r: (r["ecosystem"], r["package"]))
    assert j["deployment"]["packages"] == exp
    assert ok(api.get("/deployments/d1", T1))["deployment"]["packages"] == exp


def test_scan_entry_without_ecosystem_is_plain(api):
    """"Without it, the package is in plain." The record shows "ecosystem": "plain"."""
    ok(api.release("libz", "1.0.0", 0))
    j = ok(api.scan("d1", [{"package": "libz", "version": "1.0.0"}], 1), 200)
    assert j["deployment"]["packages"] == [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}]


def test_advisory_and_exposure_records(api):
    """"{"advisory": {"advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}}" and the exposure record
    "{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}"."""
    ok(api.release("libz", "1.9", 0, eco="heron"))
    rng = [R("1.0", "2.0"), R(None, "0.5.dev1")]
    j = ok(api.advisory("A1", "libz", rng, 75, 3, lik=120, eco="heron"), 201)
    exp = {"advisory_id": "A1", "ecosystem": "heron", "package": "libz", "ranges": rng, "severity": 75,
           "likelihood": 120, "published_day": 3, "exploited_day": None,
           "amended_day": None, "withdrawn_day": None}  # stage 4: always carries both
    assert j == {"advisory": exp}
    assert ok(api.get("/advisories/A1", OPS)) == {"advisory": exp}
    exp["exploited_day"] = 4
    assert ok(api.exploited("A1", 4)) == {"advisory": exp}
    ok(api.scan("d1", {("heron", "libz"): "1.9"}, 5))
    assert api.exposures_all() == [{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "heron",
                                    "package": "libz", "version": "1.9", "via": ["libz"], "opened_day": 5, "fix_by": 35,
                                    "exploited": True, "overdue": False, "accepted_until": None}]
    # plain advisory without the field carries "plain"
    j = ok(api.advisory("A2", "libz", [R(None, None)], 10, 6), 201)
    assert j["advisory"]["ecosystem"] == "plain"


def test_advisory_id_unique_across_ecosystems(api):
    """§7 "A known advisory_id is 409 already_exists." (Q9/B8: across ecosystems)."""
    ok(api.advisory("A1", "libz", [R(None, None)], 10, 0, eco="wren"), 201)
    err(api.advisory("A1", "libz", [R(None, None)], 10, 0, eco="crane"), 409, "already_exists")


def _filter_world(api):
    for e in ECOS:
        ok(api.release("p", V1[e], 0, eco=e))
        ok(api.release("q", V1[e], 0, eco=e))
    for i, e in enumerate(ECOS):
        ok(api.advisory("A-%s" % e, "p", [R(None, None)], 10 + i, 0, eco=e))
        ok(api.advisory("B-%s" % e, "q", [R(None, None)], 20 + i, 0, eco=e))
    for d in ("d1", "d2", "d3"):
        ok(api.scan(d, {(e, n): V1[e] for e in ECOS for n in ("p", "q")}, 1))


def test_exposures_ecosystem_filter(api):
    """"GET /exposures takes one more optional query parameter, ecosystem: only the exposures of packages in that
    ecosystem." Filter before after/limit, has_more over the filtered list (Q9/B9)."""
    _filter_world(api)
    allx = api.exposures_all()
    assert len(allx) == 3 * 8
    assert [(e["deployment_id"], e["advisory_id"]) for e in allx] == \
        sorted((e["deployment_id"], e["advisory_id"]) for e in allx)
    for e in ECOS:
        exp = [x for x in allx if x["ecosystem"] == e]
        assert len(exp) == 6
        assert api.exposures_all(ecosystem=e) == exp
        assert api.exposures_all(ecosystem=e, limit=1) == exp          # pages of one with has_more
        j = ok(api.get("/exposures", OPS, params={"ecosystem": e, "limit": 6}))
        assert j == {"exposures": exp, "has_more": False}
        j = ok(api.get("/exposures", OPS, params={"ecosystem": e, "limit": 5}))
        assert j == {"exposures": exp[:5], "has_more": True}
        j = ok(api.get("/exposures", OPS, params={"ecosystem": e, "deployment_id": "d2"}))
        assert j["exposures"] == [x for x in exp if x["deployment_id"] == "d2"] and not j["has_more"]
        j = ok(api.get("/exposures", OPS, params={"ecosystem": e, "after": "d1/B-%s" % e}))
        assert j["exposures"] == [x for x in exp if x["deployment_id"] > "d1"]
        # a team sees only its own deployments' exposures in that ecosystem
        j = ok(api.get("/exposures", T2, params={"ecosystem": e}))
        assert j["exposures"] == [x for x in exp if x["deployment_id"] == "d3"]


@pytest.mark.parametrize("bad", ["npm", "", "Plain", "plain ", "*"])
def test_exposures_ecosystem_filter_invalid(api, bad):
    """"Any other value is 422 validation_failed." (query ecosystem, Q6)"""
    err(api.get("/exposures", OPS, params={"ecosystem": bad}), 422, "validation_failed")


def test_exposures_ecosystem_repeated_is_422(api):
    """R10 continues: a repeated known parameter is 422 (Q6)."""
    err(api.get("/exposures?ecosystem=wren&ecosystem=wren", OPS), 422, "validation_failed")


def test_plan_upgrade_records_carry_ecosystem(api):
    """"{"plan": {..., "upgrades": [{"deployment_id": "d1", "ecosystem": "heron", "package": "libz",
    "version": "2.0"}]}}\""""
    ok(api.release("libz", "1.0", 0, eco="heron"))
    ok(api.release("libz", "2.0", 0, eco="heron"))
    ok(api.scan("d1", {("heron", "libz"): "1.0"}, 0))
    ok(api.advisory("A1", "libz", [R(None, "2.0")], 95, 0, eco="heron"))
    p = ok(api.plan(0, 1), 201)["plan"]
    assert p["day"] == 0 and p["slots"] == 1
    assert len(p["upgrades"]) == 1
    u = p["upgrades"][0]
    assert set(u) == {"deployment_id", "ecosystem", "package", "version"}
    assert (u["deployment_id"], u["ecosystem"], u["package"]) == ("d1", "heron", "libz")
    assert u["version"] in ("2.0", "2.0.0", "2.0.0.0", "2.0.0.0.0", "2", "0!2.0")
