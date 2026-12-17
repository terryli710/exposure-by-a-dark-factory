"""HTTP routing: auth, permissions, path ids, bodies, in the §4 check order."""
import json
import re
from urllib.parse import parse_qs, unquote, urlsplit

from . import bodies
from . import validate as v
from .service import OPS, error

_BEARER = re.compile(r"[Bb][Ee][Aa][Rr][Ee][Rr] +(\S(?:.*\S)?)\s*")


class Reply(Exception):
    def __init__(self, status, payload=None, text=None):
        self.status = status
        self.payload = payload
        self.text = text


def fail(status, code, message=None):
    raise Reply(status, error(code, message))


# route table: (method, pattern) -> (handler name, allowed caller kinds)
ROUTES = [
    ("POST", ("tokens",), "tokens", {"ops"}),
    ("POST", ("releases",), "release", {"feed"}),
    ("POST", ("advisories",), "advisory", {"feed"}),
    ("POST", ("advisories", "*", "exploited"), "exploited", {"feed"}),
    ("GET", ("advisories", "*"), "get_advisory", {"ops"}),
    ("POST", ("deployments", "*", "scans"), "scan", {"scanner"}),
    ("GET", ("deployments", "*"), "get_deployment", {"team", "ops"}),
    ("POST", ("deployments", "*", "changes"), "change", {"ops"}),
    ("GET", ("exposures",), "exposures", {"team", "ops"}),
    ("POST", ("plans",), "plan", {"ops"}),
    ("GET", ("summary",), "summary", {"ops"}),
]


def match(method, parts):
    for m, pattern, name, allowed in ROUTES:
        if m != method or len(pattern) != len(parts):
            continue
        pid = None
        for want, got in zip(pattern, parts):
            if want == "*":
                pid = got
            elif want != got:
                break
        else:
            return name, pid, allowed
    return None


def parse_json(raw):
    try:
        text = raw.decode("utf-8-sig")
        return json.loads(text, parse_constant=_no_constant)
    except Exception:
        fail(422, "validation_failed", "body is not valid JSON")


def _no_constant(name):
    raise ValueError(name)


def handle(svc, method, target, headers, raw):
    """Return (status, payload dict | None, preformatted text | None)."""
    try:
        return _handle(svc, method, target, headers, raw)
    except Reply as r:
        return r.status, r.payload, r.text
    except Exception:
        return 422, error("validation_failed", "request could not be read"), None


def _handle(svc, method, target, headers, raw):
    split = urlsplit(target)
    parts = [unquote(p) for p in split.path.split("/")[1:]]
    if parts and parts[-1] == "" and len(parts) > 1:
        parts = parts[:-1]
    if method == "HEAD":
        method = "GET"
    if parts == ["health"] and method == "GET":
        return 200, {"status": "ok"}, None
    if parts[:1] == ["_test"]:
        return _test(svc, method, parts, raw)
    route = match(method, parts)
    if route is None:
        fail(404, "not_found", "no such route")
    name, pid, allowed = route
    with svc.lock:
        st = svc.state
        caller = _caller(st, headers)
        kind = "team" if caller.startswith("team:") else caller
        if kind not in allowed:
            fail(403, "forbidden", "caller may not make this call")
        # path ids
        if name in ("exploited", "get_advisory"):
            if pid not in st.advisories:
                fail(404, "not_found", "unknown advisory")
        elif pid is not None:
            dep = st.deployments.get(pid)
            if dep is None or (kind == "team" and dep.team_id != caller[5:]):
                fail(404, "not_found", "unknown deployment")
        if method == "GET":
            return _read(st, name, pid, caller, kind, split.query)
        body = parse_json(raw)
        try:
            args = OPS[name][0](body)
        except v.Invalid as e:
            fail(422, "validation_failed", str(e))
        key = _header(headers, "idempotency-key")
        if key is None or not 1 <= len(key) <= 200:
            fail(422, "validation_failed", "Idempotency-Key header of 1 to 200 characters required")
        path = "/" + "/".join(parts)
        status, text = svc.commit(caller, method, path, key, body, name, pid, args)
        return status, None, text


def _header(headers, name):
    for k, val in headers:
        if k.lower() == name:
            return val
    return None


def _caller(st, headers):
    auth = _header(headers, "authorization")
    if auth is None:
        fail(401, "unauthenticated", "missing token")
    m = _BEARER.fullmatch(auth.strip())
    if not m or m.group(1) not in st.tokens:
        fail(401, "unauthenticated", "unknown token")
    return st.tokens[m.group(1)]


def _read(st, name, pid, caller, kind, query):
    if name == "get_advisory":
        return 200, {"advisory": st.advisories[pid].to_json()}, None
    if name == "get_deployment":
        return 200, {"deployment": st.deployments[pid].to_json()}, None
    if name == "summary":
        return 200, st.summary(), None
    # exposures
    params = parse_qs(query, keep_blank_values=True)
    one = {}
    for k in ("deployment_id", "limit", "after"):
        if k in params:
            vals = params[k]
            if len(vals) != 1 or vals[0] == "":
                fail(422, "validation_failed", f"{k} must be given once and non-empty")
            one[k] = vals[0]
    limit = 100
    if "limit" in one:
        if not re.fullmatch(r"[0-9]{1,6}", one["limit"]) or not 1 <= int(one["limit"]) <= 500:
            fail(422, "validation_failed", "limit must be 1 to 500")
        limit = int(one["limit"])
    after = None
    if "after" in one:
        pieces = one["after"].split("/")
        if len(pieces) != 2 or not all(v.is_ident(p) for p in pieces):
            fail(422, "validation_failed", "after must be <deployment_id>/<advisory_id>")
        after = (pieces[0], pieces[1])
    if "deployment_id" in one:
        dep = st.deployments.get(one["deployment_id"])
        if dep is None or (kind == "team" and dep.team_id != caller[5:]):
            fail(404, "not_found", "unknown deployment")
        dep_ids = [dep.id]
    elif kind == "team":
        team = caller[5:]
        dep_ids = [d for d in st.dep_order if st.deployments[d].team_id == team]
    else:
        dep_ids = st.dep_order
    items, more = st.list_exposures(dep_ids, after, limit)
    return 200, {"exposures": items, "has_more": more}, None


def _test(svc, method, parts, raw):
    if parts == ["_test", "reset"] and method == "POST":
        body = parse_json(raw)
        try:
            bodies.reset_body(body)
        except v.Invalid as e:
            fail(422, "validation_failed", str(e))
        with svc.lock:
            svc.reset(body)
        return 204, None, None
    if parts == ["_test", "export"] and method == "GET":
        with svc.lock:
            return 200, None, svc.export()
    if parts == ["_test", "import"] and method == "POST":
        doc = parse_json(raw)
        with svc.lock:
            if not svc.import_doc(doc):
                fail(422, "validation_failed", "not a document this service exported")
        return 204, None, None
    fail(404, "not_found", "no such route")
