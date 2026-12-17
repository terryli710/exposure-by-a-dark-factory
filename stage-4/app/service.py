"""The service core: the state, its durable log, retries (§12) and transfer (§13).

`execute` runs steps 5-7 of the §4 check order (repeated key, stale_time, state)
for one validated mutating request. Live requests and log replay both use it.
"""
import ctypes
import gc
import hashlib
import json
import os
import sys
import threading

from . import bodies, planner
from .state import Refusal, Reply, State
from .store import Log, dumps, verify_export, LEGACY

EMPTY_BASE = {"teams": [], "deployments": []}

# operation name -> (body parser, apply(state, caller, path_id, args, recorded))
OPS = {
    "tokens": (bodies.tokens, lambda st, c, pid, a, rec: st.give_token(a)),
    "release": (bodies.release, lambda st, c, pid, a, rec: st.add_release(a)),
    "advisory": (bodies.advisory, lambda st, c, pid, a, rec: st.add_advisory(a)),
    "exploited": (bodies.flag, lambda st, c, pid, a, rec: st.flag_exploited(pid, a)),
    "amend": (bodies.amendment, lambda st, c, pid, a, rec: st.amend(pid, a)),
    "withdraw": (bodies.day_only, lambda st, c, pid, a, rec: st.withdraw(pid, a)),
    "accept": (bodies.acceptance, lambda st, c, pid, a, rec: st.accept(c, a)),
    "scan": (bodies.scan, lambda st, c, pid, a, rec: st.scan(pid, a)),
    "change": (bodies.change, lambda st, c, pid, a, rec: st.change(pid, a)),
    "plan": (bodies.plan, lambda st, c, pid, a, rec: st.add_plan(a, rec, planner.plan)),
    "yank": (bodies.yank, lambda st, c, pid, a, rec: st.yank(a)),
    "freeze": (bodies.freeze, lambda st, c, pid, a, rec: st.freeze(c, a)),
}

# operations whose path names an advisory (checked before the body, ruling S13)
ADVISORY_PATH = ("exploited", "amend", "withdraw", "get_advisory")
LATE_SCAN_DAYS = 14     # stage 4 "Late scans"


def parse(st, op, pid, body):
    """The validated arguments of a request body (raises validate.Invalid). An
    amendment's ranges are read in its advisory's ecosystem (the path was checked)."""
    if op == "amend":
        return bodies.amendment(body, st.advisories[pid].package[0])
    return OPS[op][0](body)


def stale(st, op, day, legacy=0):
    """§3, with stage 4's late scans: a scan may be up to 14 days lower than the highest
    accepted day, but never below the highest day of an imported document. A request an
    earlier stage's service answered is replayed under §3 as that service applied it."""
    if op == "scan" and not legacy:
        return day < max(st.max_day - LATE_SCAN_DAYS, st.scan_floor)
    return day < st.max_day


def error(code, message=None):
    return {"error": {"code": code, "message": message or code.replace("_", " ")}}


# Keys a response of an earlier stage's service did not have, by LEGACY level:
# 1 = stage-1 (no ecosystems, no requirements), 2 = stage-2 (no requirements).
# 3 = stage-3 (no amendments or withdrawals).
_NEWER_KEYS = {1: ("ecosystem", "requires", "amended_day", "withdrawn_day"),
               2: ("requires", "amended_day", "withdrawn_day"),
               3: ("amended_day", "withdrawn_day")}


def old_shape(value, drop):
    """A response as an earlier stage's service wrote it: without the keys in `drop`."""
    if isinstance(value, dict):
        return {k: old_shape(x, drop) for k, x in value.items() if k not in drop}
    if isinstance(value, list):
        return [old_shape(x, drop) for x in value]
    return value


def render(stored):
    """Response text of a remembered answer: text, or (Reply, legacy level)."""
    if isinstance(stored, str):
        return stored
    reply, legacy = stored
    value = reply.value()
    return json.dumps(old_shape(value, _NEWER_KEYS[legacy]) if legacy else value)


def digest(body):
    """What a repeated key's body is compared by (the canonical body's blake2b)."""
    return hashlib.blake2b(dumps(body).encode(), digest_size=20).digest()


def execute(st, caller, method, path, key, body, op, pid, args, recorded=None, legacy=0,
            replay=False, canon=None):
    """Return (status, response text, log entry or None).

    legacy: 1, 2 or 3 when the request was completed by the stage-1, 2 or 3 service
    (imported export), so its remembered response is kept as that service wrote it
    (stage 2 and stage 3 "Upgrades"); 0 otherwise. replay: nobody waits for the
    answer, so a scan's answer is not encoded (it is encoded if its key comes again).
    canon: the body's digest as the log line recorded it (None: work it out)."""
    st.summary_cache = None   # any write may change the summary
    if canon is None:
        canon = digest(body)
    seen = st.idem.get((caller, key))
    if seen is not None:
        if seen[0] == method and seen[1] == path and seen[2] == canon:
            return seen[3], render(seen[4]), None
        return 409, json.dumps(error("idempotency_key_reuse")), None
    if stale(st, op, args["day"], legacy):
        status, resp = 409, error("stale_time", "day is too far below the highest accepted day"
                                  if op == "scan" and not legacy else
                                  "day is lower than the highest accepted day")
    else:
        st.seq += 1     # its moment: (day, seq)
        try:
            status, resp = OPS[op][1](st, caller, pid, args, recorded)
        except Refusal as r:
            status, resp = r.status, error(r.code, r.message)
        if status in (200, 201):
            st.accepted(args["day"])
            st.writes += 1
    if op == "plan" and status == 201:
        upgrades = resp["plan"]["upgrades"]
    if isinstance(resp, Reply):
        stored = (resp, legacy)
        text = None if replay else render(stored)
    else:
        text = stored = json.dumps(old_shape(resp, _NEWER_KEYS[legacy]) if legacy else resp)
    st.idem[(caller, key)] = (method, path, canon, status, stored)
    entry = {"c": caller, "m": method, "p": path, "k": key, "b": body, "o": op, "i": pid,
             "h": canon.hex()}
    if op == "plan" and status == 201:
        entry["r"] = upgrades
    if legacy:
        entry[LEGACY] = legacy
    return status, text, entry


def rebuild(lines):
    """Replay a log (list of JSON lines) into a fresh State."""
    head = json.loads(lines[0])
    st = State(head["base"], head.get("floor", 0), head.get("scan_floor", 0))
    for line in lines[1:]:
        e = json.loads(line)
        args = parse(st, e["o"], e["i"], e["b"])
        h = e.get("h")    # lines of stage-3 logs carry the digest; older ones do not
        execute(st, e["c"], e["m"], e["p"], e["k"], e["b"], e["o"], e["i"], args, e.get("r"),
                e.get(LEGACY, 0), replay=True, canon=None if h is None else bytes.fromhex(h))
    return st



def _release():
    """Collect what the dropped state left and give the free heap back to the system,
    so a reset or an import after a large state does not stack on top of it."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass

class Service:
    def __init__(self, data_dir):
        self.lock = threading.Lock()
        self.log = Log(data_dir)
        lines = self.log.load()
        if not lines:
            lines = [dumps({"base": EMPTY_BASE})]
            self.log.replace(lines)
        else:
            self.log.open_existing(lines)
        self.state = rebuild(lines)

    # caller holds self.lock for everything below
    def commit(self, caller, method, path, key, body, op, pid, args):
        try:
            status, text, entry = execute(self.state, caller, method, path, key, body,
                                          op, pid, args)
        except Exception:
            # A fault of the service, not of the request: nothing was stored, but memory
            # may be half-changed, so restore it from the log before answering (api -> 500).
            try:
                self.state = rebuild(self.log.lines)
            except Exception:
                sys.stderr.write("state could not be rebuilt from the log; stopping\n")
                os._exit(1)
            raise
        if entry is not None:
            try:
                self.log.append(dumps(entry))
            except Exception:
                # what is in memory no longer matches what is stored
                sys.stderr.write("log write failed; stopping\n")
                os._exit(1)
        return status, text

    def reset(self, body):
        # Let the old state, with its late-scan snapshots and views, go before the new
        # one is built, and hand the freed memory back (tester's memory note on 4be71fa).
        self.state = None
        _release()
        st = State(body)
        self.log.replace([dumps({"base": body})])
        self.state = st

    def export(self):
        return self.log.export_text()

    def import_doc(self, doc):
        """Return True when imported; False when the document is not ours."""
        verified = verify_export(doc)
        if verified is None:
            return False
        lines, level = verified
        # Let the old state go first: two full states at once may not fit the memory.
        # If the document cannot be replayed, the old state comes back from the log.
        self.state = None
        _release()
        try:
            st = rebuild(lines)
        except Exception:
            st = None
            self.state = rebuild(self.log.lines)
            return False
        if level:
            head = json.loads(lines[0])
            if level < 3:
                # stage 3 "Upgrades": no history came with the document, so `as_of` must
                # be at least the highest day it records (ruling P6, stage-1 documents alike).
                st.floor = head["floor"] = st.max_day
            # stage 4 "Upgrades": no scan before the document's highest day, and `known`
            # at least that day (ruling S5: the same for stage-1 and stage-2 documents).
            st.scan_floor = head["scan_floor"] = st.max_day
            lines = [dumps(head)] + lines[1:]
        self.log.replace(lines)
        self.state = st
        _release()
        return True
