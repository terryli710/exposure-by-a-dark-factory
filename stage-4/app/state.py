"""In-memory domain state and its deterministic operations (spec §4-§11, stages 3-4).

Every mutating operation is a pure function of (state, request): the durable log
replays requests through the same functions to rebuild the state.

Time (stage 4 "Exposures over time"): every accepted request gets the next `seq`,
and a moment is (day, seq). Only scans may come late (up to 14 days below the
highest accepted day); every other request keeps §3's rule, so it always comes at
the latest moment. The state keeps:
- each deployment's scans in moment order, and its attribute changes by day;
- each advisory's events (publication, amendments, withdrawal) in moment order;
- each deployment's exposure runs (timeline.py), kept step by step for requests at
  the latest moment and worked out again for the deployment when a scan comes late;
- `open`: the runs holding now, as dep -> package -> {advisory id: opened_day}, which
  the planner reads.
Reads (reads.py) find the runs open at the end of a day, and for `known` leave out
the requests accepted from the first one with a day greater than `known` on.
"""
from bisect import bisect_left, bisect_right, insort

from . import graph
from .reads import arrays_of
from .timeline import (ADV, END_DAY, END_SEQ, LOC, START_DAY, START_SEQ, Event, contains,
                       fix_days, resume)

INF = float("inf")


class Refusal(Exception):
    def __init__(self, status, code, message=""):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message or code


def fix_by_for(opened_day, severity):
    return opened_day + fix_days(severity)


class Scan:
    """What one accepted scan reported. `via` is worked out on first read."""
    __slots__ = ("day", "seq", "packages", "texts", "via")

    def __init__(self, day, seq, packages, texts):
        self.day = day
        self.seq = seq
        self.packages = packages   # (ecosystem, package) -> version key
        self.texts = texts         # (ecosystem, package) -> version text as scanned
        self.via = None


_NO_SCAN = Scan(None, -1, {}, {})
_NO_SCAN.via = {}


class Deployment:
    __slots__ = ("id", "team_id", "criticality", "windows", "packages", "texts",
                 "last_scan_day", "frozen_spans", "attr_days", "attrs", "scan_keys", "scans",
                 "runs_by_loc", "closed", "open_runs", "dead", "gen", "dirty", "tracked",
                 "snaps", "snap_seqs")

    def __init__(self, dep_id, team_id, criticality, windows):
        self.id = dep_id
        self.team_id = team_id
        self.criticality = criticality
        self.windows = list(windows)
        self.packages = {}  # (ecosystem, package) -> version key (scan at the latest moment)
        self.texts = {}     # (ecosystem, package) -> version text as that scan wrote it
        self.last_scan_day = None
        self.frozen_spans = []   # sorted, disjoint, non-adjacent [from, until] day spans
        self.attr_days = [-1]    # history of (criticality, windows), by the day it applies from
        self.attrs = [(criticality, self.windows)]
        self.scan_keys = []      # (day, seq) of every scan, in moment order
        self.scans = []
        # exposure runs (timeline.py): every run by its LOC (None: replaced by a late
        # scan), the ended ones in the order of their end, and the ones that hold now
        self.runs_by_loc = []
        self.closed = []
        self.open_runs = {}      # advisory id -> its run that holds now
        self.dead = 0            # None entries in runs_by_loc
        self.gen = 0             # grows when runs_by_loc is renumbered (reads.py)
        self.dirty = []          # LOCs ended or replaced since reads.py last looked
        self.tracked = False     # reads.py keeps arrays of the runs (then `dirty` is kept)
        # one per late scan, in seq order: (seq, day, runs it replaced as arrays) -- the
        # runs a `known` read that leaves the late scan out sees (reads.py)
        self.snaps = []
        self.snap_seqs = []

    # ---- freezes (merged spans, so lookups do not grow with the number of freezes)
    def add_freeze(self, start, until):
        spans = self.frozen_spans
        i = bisect_left(spans, [start, start])
        if i > 0 and spans[i - 1][1] >= start - 1:
            i -= 1
        j = i
        while j < len(spans) and spans[j][0] <= until + 1:
            start = min(start, spans[j][0])
            until = max(until, spans[j][1])
            j += 1
        spans[i:j] = [[start, until]]

    def frozen_until(self, day):
        """The last day of the freeze span covering `day`, or None when not frozen."""
        spans = self.frozen_spans
        i = bisect_right(spans, [day, INF]) - 1
        if i >= 0 and spans[i][0] <= day <= spans[i][1]:
            return spans[i][1]
        return None

    def frozen(self, day):
        return self.frozen_until(day) is not None

    # ---- history
    def scan_at(self, day, cut=None):
        """The last scan up to the end of `day`; cut: only scans accepted before it."""
        i = bisect_right(self.scan_keys, (day, INF)) - 1
        while i >= 0 and cut is not None and self.scans[i].seq >= cut:
            i -= 1
        return self.scans[i] if i >= 0 else _NO_SCAN

    @property
    def runs(self):
        """Every run (six fields), for the tests."""
        return [r[:LOC] for r in self.runs_by_loc if r is not None]

    def replaced_at(self, cut, day):
        """The runs a `known` read at the end of `day` sees instead of the current ones:
        those the first scan accepted at or after `cut` that speaks of a day up to `day`
        replaced (None: no such scan)."""
        for i in range(bisect_left(self.snap_seqs, cut), len(self.snaps)):
            if self.snaps[i][1] <= day:
                return self.snaps[i][2]
        return None

    def attrs_at(self, day):
        return self.attrs[bisect_right(self.attr_days, day) - 1]

    def current_scan(self):
        return self.scans[-1] if self.scans else _NO_SCAN

    def to_json(self, as_of=None):
        if as_of is None:
            return self.json_of(self.attrs[-1], self.current_scan())
        return self.json_of(self.attrs_at(as_of), self.scan_at(as_of))

    def json_of(self, attrs, scan):
        crit, wins = attrs
        return {
            "deployment_id": self.id,
            "team_id": self.team_id,
            "criticality": crit,
            "windows": list(wins),
            "packages": [{"ecosystem": p[0], "package": p[1], "version": scan.texts[p]}
                         for p in sorted(scan.packages)],
            "last_scan_day": scan.day,
        }


class Reply:
    """The answer to a scan, encoded only when asked for: a repeated key is rare, and
    the log of a hot quarter replays tens of thousands of scans on import. It holds
    what the answer was made of; none of it changes later (a change of criticality or
    windows adds a new attrs tuple, and a scan record is never altered)."""
    __slots__ = ("dep", "attrs", "scan")

    def __init__(self, dep):
        self.dep, self.attrs, self.scan = dep, dep.attrs[-1], dep.current_scan()

    def value(self):
        return {"deployment": self.dep.json_of(self.attrs, self.scan)}


class Advisory:
    __slots__ = ("id", "package", "ranges", "raw_ranges", "severity", "likelihood",
                 "published_day", "exploited_day", "flag_seq", "amended_day",
                 "withdrawn_day", "events", "event_days")

    def __init__(self, adv_id, package, ranges, raw_ranges, severity, likelihood, day, seq):
        self.id = adv_id
        self.package = package
        self.ranges = ranges          # current values (the planner reads these)
        self.raw_ranges = raw_ranges
        self.severity = severity
        self.likelihood = likelihood
        self.published_day = day
        self.exploited_day = None
        self.flag_seq = None          # seq of the flag (`known` leaves it out before it)
        self.amended_day = None
        self.withdrawn_day = None
        self.events = [Event(day, seq, ranges, severity)]
        self.event_days = [day]

    def add_event(self, day, seq, ranges, severity):
        self.events.append(Event(day, seq, ranges, severity))
        self.event_days.append(day)

    def severity_at(self, day):
        """Severity at the end of `day` (rule 5: "on the day read")."""
        i = bisect_right(self.event_days, day) - 1
        return self.events[max(i, 0)].severity

    def exploited_at(self, day, cut=None):
        return (self.exploited_day is not None and self.exploited_day <= day
                and (cut is None or self.flag_seq < cut))

    def to_json(self):
        return {
            "advisory_id": self.id,
            "ecosystem": self.package[0],
            "package": self.package[1],
            "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]}
                       for r in self.raw_ranges],
            "severity": self.severity,
            "likelihood": self.likelihood,
            "published_day": self.published_day,
            "exploited_day": self.exploited_day,
            "amended_day": self.amended_day,
            "withdrawn_day": self.withdrawn_day,
        }


class Ids(list):
    """Advisory ids in the order they were published, with a set for membership."""
    __slots__ = ("set",)

    def __init__(self, ids=()):
        super().__init__(ids)
        self.set = set(self)

    def append(self, adv_id):
        super().append(adv_id)
        self.set.add(adv_id)



def _end_moment(run):
    return (run[END_DAY], run[END_SEQ])


class State:
    def __init__(self, reset_body, floor=0, scan_floor=0):
        """reset_body is an already validated §4 reset document. floor: the lowest
        `as_of` allowed; scan_floor: the lowest day of a scan and of `known` (an
        imported earlier stage's document has no such history)."""
        self.max_day = 0
        self.floor = floor
        self.scan_floor = scan_floor
        self.seq = 0               # seq of the request being applied (moment order)
        self.rise_days = []        # each new highest accepted day ...
        self.rise_seqs = []        # ... and the seq of the request that reached it
        self.history = 0           # grows whenever a past day's end changes (late scan, flag)
        self.teams = {}            # team_id -> current token
        self.tokens = {}           # token -> caller key ("ops", "feed", "scanner", "team:<id>")
        self.held = set()          # every token any caller holds or has held
        self.role_token = {}       # "ops"/"feed"/"scanner" -> current token
        for t in reset_body["teams"]:
            self._set_token("team:" + t["team_id"], t["token"])
            self.teams[t["team_id"]] = t["token"]
        for role in ("feed", "scanner", "ops"):
            if role + "_token" in reset_body:   # absent only before the first reset
                self._set_token(role, reset_body[role + "_token"])
        self.deployments = {}
        for d in reset_body["deployments"]:
            self.deployments[d["deployment_id"]] = Deployment(
                d["deployment_id"], d["team_id"], d["criticality"], d["windows"])
        self.dep_order = sorted(self.deployments)
        self.dep_index = {d: i for i, d in enumerate(self.dep_order)}
        self.releases = {}         # (eco, package) -> sorted list of version keys
        self.release_text = {}     # (eco, package) -> {version key -> text as released}
        self.pkg_key = {}          # (eco, package) -> the one key object kept for it
        self.requires = {}         # (eco, package) -> {version key -> ((pkg, (intro, fixed)), ...)}
        # (eco, package) -> sorted distinct bounds of every range any release requires of
        # it: two versions between the same bounds are inside the same requirement ranges
        self.req_bounds = {}
        self.yanked = {}           # (eco, package) -> set of yanked version keys
        self.advisories = {}       # advisory_id -> Advisory
        self.adv_by_pkg = {}       # package -> [advisory ids]
        self.pkg_event = {}        # package -> moment of the last event of its advisories
        self.adv_pos = {}          # advisory id -> index (reads.py)
        self.adv_list = []         # advisories by that index
        self.release_day = {}      # (eco, package) -> {version key -> day released}
        # package -> {version -> [ids of the advisories that cover it now]}. Cleared for
        # the package when one of its advisories is amended or withdrawn.
        self.hits = {}
        # The same by the text a version was released as. A crane version key is a long
        # nested tuple and Python does not keep a tuple's hash, so hot scans look up by
        # text (strings keep their hash). The id lists are shared with `hits`.
        self.by_text = {}          # package -> {text as released -> that text object}
        self.hits_t = {}           # package -> {text as released -> [advisory ids]}
        # dep -> {package -> {adv_id -> opened_day}}: the runs that hold now
        self.open = {d: {} for d in self.deployments}
        self.acceptances = {}      # (dep_id, adv_id) -> [(from, until)]
        self.plans = {}            # day -> plan json
        self.summary_cache = None  # GET /summary answer; cleared by every write (service.execute)
        self.past = {}             # reads.py: summaries of days before the highest
        self.views = {}            # reads.py: the latest views
        self.rows = {}             # reads.py: dep id -> its runs as arrays
        self.flat = None           # reads.py: every deployment's runs joined
        self.adv_info = None       # reads.py: advisories' id ranks and ecosystems
        self.runs_version = 0      # grows with every change of any run (reads.py)
        self.eco_ids = {}          # reads.py: ecosystem -> small number
        self.writes = 0            # grows with every accepted request (service.execute)
        self.idem = {}             # (caller, key) -> (method, path, digest of canon body, status, text)

    # ---- moments --------------------------------------------------------------
    def accepted(self, day):
        """Called after a request is accepted (200/201) with its day."""
        if day > self.max_day:
            self.max_day = day
            self.rise_days.append(day)
            self.rise_seqs.append(self.seq)

    def cut_of(self, known):
        """The seq of the first accepted request with a day greater than `known`
        (stage 4 "Reading what was known", ruling S4); None when there is none."""
        i = bisect_right(self.rise_days, known)
        return self.rise_seqs[i] if i < len(self.rise_seqs) else None

    # ---- callers -------------------------------------------------------------
    def _set_token(self, caller, token):
        self.tokens[token] = caller
        self.held.add(token)
        if not caller.startswith("team:"):
            self.role_token[caller] = token

    def give_token(self, args):
        target, token = args["target"], args["token"]
        if target.startswith("team:") and target[5:] not in self.teams:
            raise Refusal(404, "not_found", "unknown team")
        if token in self.held:
            raise Refusal(409, "token_taken", "token already held")
        if target.startswith("team:"):
            old = self.teams[target[5:]]
            self.teams[target[5:]] = token
        else:
            old = self.role_token.get(target)
        self.tokens.pop(old, None)
        self._set_token(target, token)
        return 200, {"token": dict(args["echo"], day=args["day"])}

    # ---- feed: releases --------------------------------------------------------
    def add_release(self, args):
        pkg, ver = args["package"], args["version"]
        pkg = self.pkg_key.setdefault(pkg, pkg)
        texts = self.release_text.setdefault(pkg, {})
        if ver in texts:
            raise Refusal(409, "already_released", "release already published")
        texts[ver] = args["text"]
        self.release_day.setdefault(pkg, {})[ver] = args["day"]
        self.by_text.setdefault(pkg, {})[args["text"]] = args["text"]
        lst = self.releases.setdefault(pkg, [])
        lst.insert(bisect_left(lst, ver), ver)
        if args["requires"]:
            self.requires.setdefault(pkg, {})[ver] = args["requires"]
            for req_pkg, (intro, fixed) in args["requires"]:
                bounds = self.req_bounds.setdefault(req_pkg, [])
                for b in (intro, fixed):
                    if b is not None:
                        i = bisect_left(bounds, b)
                        if i == len(bounds) or bounds[i] != b:
                            bounds.insert(i, b)
        return 201, {"release": {"ecosystem": pkg[0], "package": pkg[1],
                                 "version": args["text"], "day": args["day"],
                                 "requires": args["raw_requires"]}}

    def requirements(self, pkg, ver):
        """((required package, (introduced, fixed)), ...) of the release pkg@ver."""
        return self.requires.get(pkg, {}).get(ver, ())

    def is_released(self, pkg, ver):
        return ver in self.release_text.get(pkg, ())

    def yank(self, args):
        pkg, ver = args["package"], args["version"]
        if not self.is_released(pkg, ver):
            raise Refusal(409, "unknown_release", f"{pkg[0]} {pkg[1]} has no such release")
        yanked = self.yanked.setdefault(pkg, set())
        if ver in yanked:
            raise Refusal(409, "already_yanked", "release already yanked")
        yanked.add(ver)
        return 200, {"yank": {"ecosystem": pkg[0], "package": pkg[1],
                              "version": self.release_text[pkg][ver], "day": args["day"]}}

    def is_yanked(self, pkg, ver):
        return ver in self.yanked.get(pkg, ())

    def freeze(self, caller, args):
        dep = self._own_deployment(caller, args["deployment_id"])
        dep.add_freeze(args["from"], args["until"])
        return 201, {"freeze": {"deployment_id": dep.id, "from": args["from"],
                                "until": args["until"], "day": args["day"]}}

    def _own_deployment(self, caller, dep_id):
        dep = self.deployments.get(dep_id)
        if dep is None or (caller.startswith("team:") and dep.team_id != caller[5:]):
            raise Refusal(404, "not_found", "unknown deployment")
        return dep

    # ---- feed: advisories --------------------------------------------------------
    def add_advisory(self, args):
        if args["advisory_id"] in self.advisories:
            raise Refusal(409, "already_exists", "advisory already exists")
        day = args["day"]
        adv = Advisory(args["advisory_id"], args["package"], args["ranges"],
                       args["raw_ranges"], args["severity"], args["likelihood"], day, self.seq)
        self.advisories[adv.id] = adv
        self.adv_pos[adv.id] = len(self.adv_pos)
        self.adv_list.append(adv)
        self.adv_by_pkg.setdefault(adv.package, []).append(adv.id)
        self.pkg_event[adv.package] = (day, self.seq)
        for v, ids in self.hits.get(adv.package, {}).items():
            if contains(adv.ranges, v):
                ids.append(adv.id)
        self._recover(adv, day)
        return 201, {"advisory": adv.to_json()}

    def _recover(self, adv, day):
        """Open and close runs of adv at the latest moment, after its coverage changed."""
        ranges = adv.events[-1].ranges
        for dep_id, dep in self.deployments.items():
            v = dep.packages.get(adv.package)
            holds = adv.id in dep.open_runs
            now = v is not None and ranges is not None and contains(ranges, v)
            if now and not holds:
                self._open_run(dep, adv.id, adv.package, day)
            elif holds and not now:
                self._close_run(dep, adv.id, adv.package, day)

    def _usable(self, adv_id):
        adv = self.advisories[adv_id]
        if adv.withdrawn_day is not None:
            raise Refusal(409, "withdrawn", "advisory was withdrawn")
        return adv

    def amend(self, adv_id, args):
        adv = self._usable(adv_id)
        day = args["day"]
        if "ranges" in args:
            adv.ranges, adv.raw_ranges = args["ranges"], args["raw_ranges"]
        if "severity" in args:
            adv.severity = args["severity"]
        adv.amended_day = day
        adv.add_event(day, self.seq, adv.ranges, adv.severity)
        self._forget_hits(adv.package, day)
        self._recover(adv, day)
        return 200, {"advisory": adv.to_json()}

    def withdraw(self, adv_id, args):
        adv = self._usable(adv_id)
        day = args["day"]
        adv.withdrawn_day = day
        adv.add_event(day, self.seq, None, adv.severity)
        self._forget_hits(adv.package, day)
        self._recover(adv, day)
        return 200, {"advisory": adv.to_json()}

    def _forget_hits(self, pkg, day):
        """After an amendment or withdrawal (at the latest moment) of an advisory of pkg."""
        self.pkg_event[pkg] = (day, self.seq)
        self.hits.pop(pkg, None)
        self.hits_t.pop(pkg, None)

    def flag_exploited(self, adv_id, args):
        adv = self._usable(adv_id)
        if adv.exploited_day is not None:
            raise Refusal(409, "already_exploited", "advisory already flagged")
        since = args.get("since", args["day"])
        if since < adv.published_day:
            raise Refusal(409, "before_publication", "since is before the advisory's publication")
        adv.exploited_day = since
        adv.flag_seq = self.seq
        self.history += 1        # "Reading the past" shows it from `since` on (ruling S14)
        return 200, {"advisory": adv.to_json()}

    # ---- accepted risk -----------------------------------------------------------
    def accept(self, caller, args):
        dep = self._own_deployment(caller, args["deployment_id"])
        adv_id = args["advisory_id"]
        if adv_id not in dep.open_runs:
            raise Refusal(409, "not_exposed", "the deployment has no open exposure to it")
        self.acceptances.setdefault((dep.id, adv_id), []).append((args["day"], args["until"]))
        return 201, {"acceptance": {"deployment_id": dep.id, "advisory_id": adv_id,
                                    "from": args["day"], "until": args["until"]}}

    def accepted_until(self, dep_id, adv_id, day):
        """The highest `until` among the acceptances of the pair covering `day`, or None."""
        best = None
        for start, until in self.acceptances.get((dep_id, adv_id), ()):
            if start <= day <= until and (best is None or until > best):
                best = until
        return best

    # ---- runs ----------------------------------------------------------------------
    def _open_run(self, dep, adv_id, pkg, day):
        run = [adv_id, pkg, day, self.seq, None, None, len(dep.runs_by_loc)]
        self.runs_version += 1
        dep.runs_by_loc.append(run)
        dep.open_runs[adv_id] = run
        self.open[dep.id].setdefault(pkg, {})[adv_id] = day

    def _close_run(self, dep, adv_id, pkg, day):
        run = dep.open_runs.pop(adv_id)
        run[END_DAY], run[END_SEQ] = day, self.seq
        self.runs_version += 1
        dep.closed.append(run)          # in-order requests end runs in moment order
        if dep.tracked:
            dep.dirty.append(run[LOC])
        advs = self.open[dep.id][pkg]
        del advs[adv_id]
        if not advs:
            del self.open[dep.id][pkg]

    def _rework(self, dep, m):
        """Work the deployment's runs out again from moment m (a late scan's) on: the
        runs that ended before m stay; the others are replaced by timeline.resume."""
        k = bisect_left(dep.closed, m, key=_end_moment)
        self.runs_version += 1
        affected = dep.closed[k:] + list(dep.open_runs.values())
        dep.snaps.append((self.seq, m[0], arrays_of(self, affected)))
        dep.snap_seqs.append(self.seq)
        before = {r[ADV]: r for r in affected if (r[START_DAY], r[START_SEQ]) < m}
        new = resume(dep.scans, dep.scan_keys, m, before, self.adv_by_pkg, self.advisories,
                     self.advisories_holding, self.pkg_event)
        del dep.closed[k:]
        for r in affected:
            dep.runs_by_loc[r[LOC]] = None
            if dep.tracked:
                dep.dirty.append(r[LOC])
        dep.dead += len(affected)
        dep.open_runs = {}
        ended = []
        for r in new:
            r.append(len(dep.runs_by_loc))
            dep.runs_by_loc.append(r)
            if r[END_DAY] is None:
                dep.open_runs[r[ADV]] = r
            else:
                ended.append(r)
        ended.sort(key=_end_moment)
        dep.closed.extend(ended)
        now = {}
        for r in dep.open_runs.values():
            now.setdefault(r[1], {})[r[0]] = r[2]
        self.open[dep.id] = now
        if dep.dead > 64 and dep.dead * 2 > len(dep.runs_by_loc):     # renumber
            dep.runs_by_loc = [r for r in dep.runs_by_loc if r is not None]
            for i, r in enumerate(dep.runs_by_loc):
                r[LOC] = i
            dep.dead = 0
            dep.dirty = []
            dep.gen += 1

    # ---- scanner / ops on deployments ----------------------------------------
    def scan(self, dep_id, args):
        # the history keeps every scan: reuse the release's key and text objects
        new, texts, as_released = {}, {}, {}
        by_text, release_text = self.by_text, self.release_text
        for pkg, (ver, text) in args["packages"].items():
            released = by_text.get(pkg, {}).get(text)     # spelled as released
            if released is None:
                released = release_text.get(pkg, {}).get(ver)   # spelled another way
                if released is None:
                    raise Refusal(409, "unknown_release", f"{pkg[1]} {text} is not released")
            pkg = self.pkg_key[pkg]
            new[pkg] = ver
            texts[pkg] = released if released == text else text
            as_released[pkg] = released
        dep = self.deployments[dep_id]
        day = args["day"]
        if day < self.max_day:
            return self._late_scan(dep, day, new, texts)
        for pkg in dep.packages.keys() - new.keys():      # no longer runs it
            for adv_id in list(self.open[dep_id].get(pkg, ())):
                self._close_run(dep, adv_id, pkg, day)
        # _open_run and _close_run, written out: this is the hot path of a replay
        hits_t, dep_open, open_runs = self.hits_t, self.open[dep_id], dep.open_runs
        by_loc, closed, seq = dep.runs_by_loc, dep.closed, self.seq
        dirty = dep.dirty if dep.tracked else None
        for pkg, ver in new.items():
            old = dep.packages.get(pkg)
            if old is ver or old == ver:
                continue    # the same version (perhaps spelled differently): same exposures
            released = as_released[pkg]
            holding = hits_t.get(pkg, {}).get(released)
            if holding is None:
                holding = hits_t.setdefault(pkg, {})[released] = self.advisories_holding(pkg, ver)
            current = dep_open.get(pkg)
            if current is None:
                if not holding:
                    continue
                current = dep_open[pkg] = {}
            keep = holding.set
            for adv_id in [a for a in current if a not in keep]:
                run = open_runs.pop(adv_id)
                run[END_DAY] = day
                run[END_SEQ] = seq
                closed.append(run)
                if dirty is not None:
                    dirty.append(run[LOC])
                del current[adv_id]
            for adv_id in holding:
                if adv_id not in current:      # still held: the run goes on
                    run = [adv_id, pkg, day, seq, None, None, len(by_loc)]
                    by_loc.append(run)
                    open_runs[adv_id] = run
                    current[adv_id] = day
            if not current:
                del dep_open[pkg]
            self.runs_version += 1
        last = dep.current_scan()
        if last.packages == new and last.texts == texts:
            new, texts = last.packages, last.texts       # share an unchanged report
        record = Scan(day, self.seq, new, texts)
        if new is last.packages:
            record.via = last.via
        dep.packages = new
        dep.texts = texts
        dep.last_scan_day = day
        dep.scan_keys.append((day, self.seq))
        dep.scans.append(record)
        return 200, Reply(dep)

    def _late_scan(self, dep, day, new, texts):
        """A scan dated before the highest accepted day: it changes what the deployment
        runs from its moment until the deployment's next scan (stage 4 "Late scans")."""
        record = Scan(day, self.seq, new, texts)
        i = bisect_right(dep.scan_keys, (day, self.seq))
        dep.scan_keys.insert(i, (day, self.seq))
        dep.scans.insert(i, record)
        last = dep.scans[-1]
        dep.packages, dep.texts, dep.last_scan_day = last.packages, last.texts, last.day
        self._rework(dep, (day, self.seq))
        self.history += 1
        return 200, Reply(dep)

    def advisories_holding(self, pkg, ver):
        """Ids of the advisories of pkg that cover ver now (cached per version)."""
        by_ver = self.hits.setdefault(pkg, {})
        ids = by_ver.get(ver)
        if ids is None:
            ids = by_ver[ver] = Ids(a for a in self.adv_by_pkg.get(pkg, ())
                                    if self.advisories[a].withdrawn_day is None
                                    and contains(self.advisories[a].ranges, ver))
        return ids

    def change(self, dep_id, args):
        dep = self.deployments[dep_id]
        if "criticality" in args:
            dep.criticality = args["criticality"]
        if "windows" in args:
            dep.windows = list(args["windows"])
        dep.attr_days.append(args["day"])
        dep.attrs.append((dep.criticality, dep.windows))
        return 200, {"deployment": dep.to_json()}

    # ---- plans ---------------------------------------------------------------
    def add_plan(self, args, recorded, planner):
        day = args["day"]
        if day in self.plans:
            raise Refusal(409, "already_planned", "day already has a plan")
        if recorded is not None:
            # plans recorded by a stage-1 service name no ecosystem: they are all plain
            upgrades = [u if "ecosystem" in u else
                        {"deployment_id": u["deployment_id"], "ecosystem": "plain",
                         "package": u["package"], "version": u["version"]}
                        for u in recorded]
        else:
            upgrades = planner(self, day, args["slots"])
        plan = {"day": day, "slots": args["slots"], "upgrades": upgrades}
        self.plans[day] = plan
        return 201, {"plan": plan}

    def via_of(self, scan, day=None):
        """Which packages bring each package of the scan in (§ stage 3). day: a read of
        the past, where a release made after that day requires nothing yet (P12); only
        a late scan can name such a release (S10)."""
        if day is not None and scan.day is not None and day < self.max_day:
            later = [p for p, ver in scan.packages.items()
                     if self.release_day.get(p, {}).get(ver, -1) > day]
            if later:
                def requirements(p, ver):
                    if self.release_day[p].get(ver, -1) > day:
                        return ()
                    return self.requirements(p, ver)
                return graph.via_map(scan.packages, requirements)
        if scan.via is None:
            scan.via = graph.via_map(scan.packages, self.requirements)
        return scan.via
