"""Body parsers for each mutating operation (spec §4-§10).

Each parser takes the decoded JSON body and returns validated arguments, or
raises Invalid. Parsers are pure, so the log can re-derive arguments on replay.
"""
from . import validate as v


def reset_body(body):
    v.obj(body, ("teams", "deployments", "feed_token", "scanner_token", "ops_token"))
    if not isinstance(body["teams"], list) or not isinstance(body["deployments"], list):
        raise v.Invalid("teams and deployments must be lists")
    tokens = set()

    def token(t):
        v.nonempty(t, "token")
        if t in tokens:
            raise v.Invalid("tokens must be unique")
        tokens.add(t)

    team_ids = set()
    for t in body["teams"]:
        v.obj(t, ("team_id", "token"))
        v.ident(t["team_id"], "team_id")
        if t["team_id"] in team_ids:
            raise v.Invalid("team ids must be unique")
        team_ids.add(t["team_id"])
        token(t["token"])
    for role in ("feed_token", "scanner_token", "ops_token"):
        token(body[role])
    dep_ids = set()
    for d in body["deployments"]:
        v.obj(d, ("deployment_id", "team_id", "criticality", "windows"))
        v.ident(d["deployment_id"], "deployment_id")
        if d["deployment_id"] in dep_ids:
            raise v.Invalid("deployment ids must be unique")
        dep_ids.add(d["deployment_id"])
        if not isinstance(d["team_id"], str) or d["team_id"] not in team_ids:
            raise v.Invalid("deployment team_id must be a listed team")
        v.criticality(d["criticality"])
        v.windows(d["windows"])
    return body


_DESIGNATORS = ("team_id", "feed", "scanner", "role")


def tokens(body):
    v.obj(body, ("token", "day"), _DESIGNATORS)
    v.nonempty(body["token"], "token")
    v.day(body["day"])
    named = [k for k in _DESIGNATORS if k in body]
    if len(named) != 1:
        raise v.Invalid("name exactly one of team_id, feed, scanner, role")
    key = named[0]
    val = body[key]
    if key == "team_id":
        target = "team:" + v.ident(val, "team_id")
    elif key in ("feed", "scanner"):
        if val is not True:
            raise v.Invalid(f"{key} must be true")
        target = key
    else:
        if val not in ("feed", "scanner") or not isinstance(val, str):
            raise v.Invalid("role must be feed or scanner")
        target = val
    return {"target": target, "token": body["token"], "day": body["day"], "echo": {key: val}}


def release(body):
    v.obj(body, ("package", "version", "day"))
    return {"package": v.package(body["package"]), "version": v.version(body["version"]),
            "day": v.day(body["day"])}


def advisory(body):
    v.obj(body, ("advisory_id", "package", "ranges", "severity", "likelihood", "day"))
    return {
        "advisory_id": v.ident(body["advisory_id"], "advisory_id"),
        "package": v.package(body["package"]),
        "ranges": v.ranges(body["ranges"]),
        "raw_ranges": body["ranges"],
        "severity": v.integer(body["severity"], 0, 100, "severity"),
        "likelihood": v.integer(body["likelihood"], 0, 1000, "likelihood"),
        "day": v.day(body["day"]),
    }


def day_only(body):
    v.obj(body, ("day",))
    return {"day": v.day(body["day"])}


def scan(body):
    v.obj(body, ("day", "packages"))
    v.day(body["day"])
    if not isinstance(body["packages"], list):
        raise v.Invalid("packages must be a list")
    pkgs = {}
    for p in body["packages"]:
        v.obj(p, ("package", "version"))
        name = v.package(p["package"])
        ver = v.version(p["version"])
        if name in pkgs:
            raise v.Invalid("package listed twice")
        pkgs[name] = ver
    return {"day": body["day"], "packages": pkgs}


def change(body):
    v.obj(body, ("day",), ("criticality", "windows"))
    v.day(body["day"])
    if "criticality" not in body and "windows" not in body:
        raise v.Invalid("a change needs criticality or windows")
    out = {"day": body["day"]}
    if "criticality" in body:
        out["criticality"] = v.criticality(body["criticality"])
    if "windows" in body:
        out["windows"] = v.windows(body["windows"])
    return out


def plan(body):
    v.obj(body, ("day", "slots"))
    return {"day": v.day(body["day"]), "slots": v.integer(body["slots"], 0, 1000, "slots")}
