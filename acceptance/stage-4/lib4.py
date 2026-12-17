"""Stage-4 request helpers (HTTP only)."""
from lib import FEED, OPS


def amend(api, aid, day, ranges=None, severity=None, token=FEED, **kw):
    b = {"day": day}
    if ranges is not None:
        b["ranges"] = ranges
    if severity is not None:
        b["severity"] = severity
    return api.post("/advisories/%s/amendments" % aid, token, b, **kw)


def withdraw(api, aid, day, token=FEED, **kw):
    return api.post("/advisories/%s/withdrawal" % aid, token, {"day": day}, **kw)


def flag(api, aid, day, since=None, token=FEED, **kw):
    b = {"day": day}
    if since is not None:
        b["since"] = since
    return api.post("/advisories/%s/exploited" % aid, token, b, **kw)


def accept(api, dep, aid, until, day, token=OPS, **kw):
    return api.post("/acceptances", token, {"deployment_id": dep, "advisory_id": aid, "until": until, "day": day}, **kw)


def adv_get(api, aid):
    r = api.get("/advisories/" + aid, OPS)
    assert r.status_code == 200, r.text
    return r.json()["advisory"]


def R(i=None, f=None):
    return {"introduced": i, "fixed": f}


ALL = [R(None, None)]
