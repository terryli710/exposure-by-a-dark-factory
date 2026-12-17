"""Body parsers for each mutating operation (spec §4-§10).

Each parser takes the decoded JSON body and returns validated arguments, or
raises Invalid. Parsers are pure, so the log can re-derive arguments on replay.
"""
from . import validate as v
from .versions import ECOSYSTEMS

_ECOSYSTEMS = frozenset(ECOSYSTEMS)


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


def _package(body):
    """(ecosystem, package name) of a body object carrying an optional ecosystem."""
    return (v.ecosystem(body), v.package(body["package"]))


MAX_REQUIRES = 10


def release(body):
    v.obj(body, ("package", "version", "day"), ("ecosystem", "requires"))
    pkg = _package(body)
    key, text = v.version(pkg[0], body["version"])
    requires, raw = _requires(pkg, body.get("requires", []))
    return {"package": pkg, "version": key, "text": text, "day": v.day(body["day"]),
            "requires": requires, "raw_requires": raw}


def _requires(pkg, value):
    """Stage 3 "Requirements" (rulings P8): up to 10 entries, each exactly `package`
    (another package of the release's ecosystem, at most once) and `range` (§3, in
    the ecosystem's order). Returns (parsed tuple, entries as the record shows them)."""
    if not isinstance(value, list) or len(value) > MAX_REQUIRES:
        raise v.Invalid("requires must be a list of at most 10 requirements")
    parsed, raw, named = [], [], set()
    for entry in value:
        v.obj(entry, ("package", "range"))
        name = v.package(entry["package"])
        if name == pkg[1]:
            raise v.Invalid("a release cannot require its own package")
        if name in named:
            raise v.Invalid("a requirement names a package at most once per release")
        named.add(name)
        rng = v.ranges(pkg[0], [entry["range"]])[0]
        parsed.append(((pkg[0], name), rng))
        raw.append({"package": name, "range": {"introduced": entry["range"]["introduced"],
                                               "fixed": entry["range"]["fixed"]}})
    return tuple(parsed), raw


def yank(body):
    v.obj(body, ("package", "version", "day"), ("ecosystem",))
    pkg = _package(body)
    key, _ = v.version(pkg[0], body["version"])
    return {"package": pkg, "version": key, "day": v.day(body["day"])}


def freeze(body):
    v.obj(body, ("deployment_id", "from", "until", "day"))
    dep_id = v.ident(body["deployment_id"], "deployment_id")
    day = v.day(body["day"])
    start = v.integer(body["from"], 0, None, "from")
    until = v.integer(body["until"], 0, None, "until")
    if start < day:
        raise v.Invalid("from must be at least day")
    if until < start:
        raise v.Invalid("until must be at least from")
    return {"deployment_id": dep_id, "from": start, "until": until, "day": day}


def advisory(body):
    v.obj(body, ("advisory_id", "package", "ranges", "severity", "likelihood", "day"),
          ("ecosystem",))
    pkg = _package(body)
    return {
        "advisory_id": v.ident(body["advisory_id"], "advisory_id"),
        "package": pkg,
        "ranges": v.ranges(pkg[0], body["ranges"]),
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
        # the common shape first (a hot quarter replays over a million entries on import);
        # anything else goes through the general checks, which raise the refusal
        if type(p) is dict and len(p) == 3 and "ecosystem" in p and "package" in p \
                and "version" in p and type(p["ecosystem"]) is str and p["ecosystem"] in _ECOSYSTEMS:
            pkg = (p["ecosystem"], v.package(p["package"]))
        else:
            v.obj(p, ("package", "version"), ("ecosystem",))
            pkg = _package(p)
        ver = v.version(pkg[0], p["version"])
        if pkg in pkgs:
            raise v.Invalid("package listed twice")
        pkgs[pkg] = ver    # (key, text)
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


def flag(body):
    """Stage 4 "Exploits found late": `day` and an optional `since` from 0 to `day`."""
    v.obj(body, ("day",), ("since",))
    day = v.day(body["day"])
    out = {"day": day}
    if "since" in body:
        out["since"] = v.integer(body["since"], 0, day, "since")
    return out


def amendment(body, eco):
    """Stage 4 "Amendments and withdrawals": `day` and at least one of `ranges` and
    `severity`, each as in §7 (ranges in the advisory's ecosystem)."""
    v.obj(body, ("day",), ("ranges", "severity"))
    out = {"day": v.day(body["day"])}
    if "ranges" not in body and "severity" not in body:
        raise v.Invalid("an amendment carries ranges, severity or both")
    if "ranges" in body:
        out["ranges"] = v.ranges(eco, body["ranges"])
        out["raw_ranges"] = body["ranges"]
    if "severity" in body:
        out["severity"] = v.integer(body["severity"], 0, 100, "severity")
    return out


def acceptance(body):
    """Stage 4 "Accepted risk": until is a day, at least `day`."""
    v.obj(body, ("deployment_id", "advisory_id", "until", "day"))
    day = v.day(body["day"])
    return {"deployment_id": v.ident(body["deployment_id"], "deployment_id"),
            "advisory_id": v.ident(body["advisory_id"], "advisory_id"),
            "until": v.integer(body["until"], day, None, "until"),
            "day": day}
