"""HTTP routing: auth, permissions, path ids, bodies, in the §4 check order."""
import json
import re
import traceback
from urllib.parse import parse_qs, unquote, urlsplit

from . import bodies, dashboard, notes, reads
from . import validate as v
from .service import ADVISORY_PATH, error, parse
from .versions import ECOSYSTEMS

_BEARER_PREFIX = "Bearer "   # R16: exactly this prefix; the token is everything after it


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
    ("POST", ("advisories", "*", "amendments"), "amend", {"feed"}),
    ("POST", ("advisories", "*", "withdrawal"), "withdraw", {"feed"}),
    ("POST", ("acceptances",), "accept", {"team", "ops"}),
    ("GET", ("advisories", "*"), "get_advisory", {"ops"}),
    ("POST", ("deployments", "*", "scans"), "scan", {"scanner"}),
    ("GET", ("deployments", "*"), "get_deployment", {"team", "ops"}),
    ("POST", ("deployments", "*", "changes"), "change", {"ops"}),
    ("GET", ("exposures",), "exposures", {"team", "ops"}),
    ("POST", ("plans",), "plan", {"ops"}),
    ("GET", ("summary",), "summary", {"ops"}),
    ("GET", ("dashboard", "notes"), "dashboard_notes", {"ops"}),
    ("POST", ("yanks",), "yank", {"feed"}),
    ("POST", ("freezes",), "freeze", {"team", "ops"}),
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


def parse_body(st, name, pid, body):
    """Run the operation's body parser; any failure on this input is a 422 (§4)."""
    try:
        return parse(st, name, pid, body)
    except v.Invalid as e:
        fail(422, "validation_failed", str(e))
    except Exception:
        fail(422, "validation_failed", "body does not have the required shape")


def _no_constant(name):
    raise ValueError(name)


def handle(svc, method, target, headers, raw):
    """Return (status, payload dict | None, preformatted text | None)."""
    try:
        return _handle(svc, method, target, headers, raw)
    except Reply as r:
        return r.status, r.payload, r.text
    except Exception:
        # Input is read only by the steps that turn their own failures into 404/422
        # (path, body, query); anything left is a fault of the service, not of the request.
        traceback.print_exc()
        return 500, error("internal_error", "the service could not answer this request"), None


def _handle(svc, method, target, headers, raw):
    try:
        split = urlsplit(target)
        parts = [unquote(p) for p in split.path.split("/")[1:]]
    except Exception:
        fail(404, "not_found", "no such route")
    if parts and parts[-1] == "" and len(parts) > 1:
        parts = parts[:-1]
    if method == "HEAD":
        method = "GET"
    if parts == ["health"] and method == "GET":
        return 200, {"status": "ok"}, None
    if parts == ["dashboard"] and method == "GET":
        raise Reply(200, None, dashboard.PAGE)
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
        if name in ADVISORY_PATH:
            if pid not in st.advisories:
                fail(404, "not_found", "unknown advisory")
        elif pid is not None:
            dep = st.deployments.get(pid)
            if dep is None or (kind == "team" and dep.team_id != caller[5:]):
                fail(404, "not_found", "unknown deployment")
        if method == "GET":
            return _read(st, name, pid, caller, kind, split.query)
        body = parse_json(raw)
        args = parse_body(st, name, pid, body)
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
    if not auth.startswith(_BEARER_PREFIX):
        fail(401, "unauthenticated", "Authorization must be 'Bearer <token>'")
    token = auth[len(_BEARER_PREFIX):]
    if token not in st.tokens:
        fail(401, "unauthenticated", "unknown token")
    return st.tokens[token]


def _query(query, names):
    """The given query parameters, each once and non-empty (R10); others are ignored."""
    try:
        params = parse_qs(query, keep_blank_values=True)
    except Exception:
        fail(422, "validation_failed", "query string could not be read")
    one = {}
    for k in names:
        if k in params:
            vals = params[k]
            if len(vals) != 1 or vals[0] == "":
                fail(422, "validation_failed", f"{k} must be given once and non-empty")
            one[k] = vals[0]
    return one


def _as_of(st, one):
    """Stage 3 "Reading the past" (P4, P6): a day from the floor to the highest
    accepted day, written as a canonical decimal; None when not given."""
    if "as_of" not in one:
        return None
    text = one["as_of"]
    if not re.fullmatch(r"0|[1-9][0-9]*", text) or len(text) > 400:
        fail(422, "validation_failed", "as_of must be a day up to the highest accepted day")
    day = int(text)
    if day > st.max_day:
        fail(422, "validation_failed", "as_of must be a day up to the highest accepted day")
    if day < st.floor:
        fail(422, "validation_failed",
             f"as_of must be at least {st.floor}: earlier days came from an imported document")
    return day


def _known(st, one, as_of):
    """Stage 4 "Reading what was known": with `as_of`, a day from `as_of` up to the
    highest accepted day (and, after an import, at least the document's highest day);
    checked after `as_of`. None when not given."""
    if "known" not in one:
        return None
    text = one["known"]
    if as_of is None:
        fail(422, "validation_failed", "known needs as_of")
    if not re.fullmatch(r"0|[1-9][0-9]*", text) or len(text) > 400:
        fail(422, "validation_failed", "known must be a day from as_of up to the highest accepted day")
    day = int(text)
    if not as_of <= day <= st.max_day:
        fail(422, "validation_failed", "known must be a day from as_of up to the highest accepted day")
    if day < st.scan_floor:
        fail(422, "validation_failed",
             f"known must be at least {st.scan_floor}: earlier days came from an imported document")
    return day


def _read(st, name, pid, caller, kind, query):
    if name == "get_advisory":
        return 200, {"advisory": st.advisories[pid].to_json()}, None
    if name == "get_deployment":
        as_of = _as_of(st, _query(query, ("as_of",)))
        return 200, {"deployment": st.deployments[pid].to_json(as_of)}, None
    if name == "dashboard_notes":
        _query(query, ())
        return 200, notes.dashboard_notes(st), None
    if name == "summary":
        one = _query(query, ("as_of", "known"))
        as_of = _as_of(st, one)
        return 200, reads.summary(st, as_of, _known(st, one, as_of)), None
    # exposures
    one = _query(query, ("deployment_id", "limit", "after", "ecosystem", "as_of", "known"))
    limit = 100
    if "limit" in one:
        if not re.fullmatch(r"[0-9]{1,6}", one["limit"]) or not 1 <= int(one["limit"]) <= 500:
            fail(422, "validation_failed", "limit must be 1 to 500")
        limit = int(one["limit"])
    ecosystem = one.get("ecosystem")
    if ecosystem is not None and ecosystem not in ECOSYSTEMS:
        fail(422, "validation_failed", "ecosystem must be plain, wren, heron or crane")
    after = None
    if "after" in one:
        pieces = one["after"].split("/")
        if len(pieces) != 2 or not all(v.is_ident(p) for p in pieces):
            fail(422, "validation_failed", "after must be <deployment_id>/<advisory_id>")
        after = (pieces[0], pieces[1])
    as_of = _as_of(st, one)
    known = _known(st, one, as_of)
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
    items, more = reads.list_exposures(st, dep_ids, after, limit, ecosystem, as_of, known)
    return 200, {"exposures": items, "has_more": more}, None


def _test(svc, method, parts, raw):
    if parts == ["_test", "reset"] and method == "POST":
        body = parse_json(raw)
        try:
            bodies.reset_body(body)
        except v.Invalid as e:
            fail(422, "validation_failed", str(e))
        except Exception:
            fail(422, "validation_failed", "body does not have the required shape")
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
