"""In-memory domain state and its deterministic operations (spec §4-§11, stage 3).

Every mutating operation is a pure function of (state, request): the durable log
replays requests through the same functions to rebuild the state.

History (stage 3 "Reading the past"): accepted requests come in non-decreasing
`day` order (stale_time), so the fleet at the end of day x is the state after the
last accepted request with day <= x. The state keeps what reads need for any x:
- each deployment's attribute changes and scans, as lists ordered by day;
- exposures that have closed, per deployment, ordered by the day they closed.
An exposure open at the end of x is one with opened_day <= x that is still open,
or closed on a day > x.
"""
from bisect import bisect_left, bisect_right
from collections import OrderedDict

import numpy as np

from . import graph
from .history import FIX_CHOICES, Closed, Days, fix_days_of


class Refusal(Exception):
    def __init__(self, status, code, message=""):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message or code


def fix_by_for(opened_day, severity):
    if severity >= 90:
        return opened_day + 7
    if severity >= 70:
        return opened_day + 30
    if severity >= 40:
        return opened_day + 90
    return opened_day + 180


def contains(ranges, v):
    for intro, fixed in ranges:
        if (intro is None or v >= intro) and (fixed is None or v < fixed):
            return True
    return False


class Scan:
    """What one accepted scan reported. `via` is worked out on first read."""
    __slots__ = ("day", "packages", "texts", "via")

    def __init__(self, day, packages, texts):
        self.day = day
        self.packages = packages   # (ecosystem, package) -> version key
        self.texts = texts         # (ecosystem, package) -> version text as scanned
        self.via = None


_NO_SCAN = Scan(None, {}, {})
_NO_SCAN.via = {}


class Deployment:
    __slots__ = ("id", "team_id", "criticality", "windows", "packages", "texts",
                 "last_scan_day", "frozen_spans", "attr_days", "attrs", "scan_days", "scans")

    def __init__(self, dep_id, team_id, criticality, windows):
        self.id = dep_id
        self.team_id = team_id
        self.criticality = criticality
        self.windows = list(windows)
        self.packages = {}  # (ecosystem, package) -> version key (latest scan)
        self.texts = {}     # (ecosystem, package) -> version text as the latest scan wrote it
        self.last_scan_day = None
        self.frozen_spans = []   # sorted, disjoint, non-adjacent [from, until] day spans
        self.attr_days = [-1]    # history of (criticality, windows), by the day it applies from
        self.attrs = [(criticality, self.windows)]
        self.scan_days = []      # history of scans, by day
        self.scans = []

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
        i = bisect_right(spans, [day, float("inf")]) - 1
        if i >= 0 and spans[i][0] <= day <= spans[i][1]:
            return spans[i][1]
        return None

    def frozen(self, day):
        return self.frozen_until(day) is not None

    # ---- history
    def scan_at(self, day):
        i = bisect_right(self.scan_days, day) - 1
        return self.scans[i] if i >= 0 else _NO_SCAN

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
                 "published_day", "exploited_day")

    def __init__(self, adv_id, package, ranges, raw_ranges, severity, likelihood, day):
        self.id = adv_id
        self.package = package
        self.ranges = ranges
        self.raw_ranges = raw_ranges
        self.severity = severity
        self.likelihood = likelihood
        self.published_day = day
        self.exploited_day = None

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
        }


PAST_SUMMARIES = 256   # answers kept for days that can no longer change


class State:
    def __init__(self, reset_body, floor=0):
        """reset_body is an already validated §4 reset document. floor: the lowest
        `as_of` allowed (an imported stage-1/stage-2 document has no history)."""
        self.max_day = 0
        self.floor = floor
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
        self.releases = {}         # (eco, package) -> sorted list of version keys
        self.release_text = {}     # (eco, package) -> {version key -> text as released}
        self.pkg_key = {}          # (eco, package) -> the one key object kept for it
        self.requires = {}
        # (eco, package) -> sorted distinct bounds of every range any release requires of
        # it: two versions between the same bounds are inside the same requirement ranges
        self.req_bounds = {}         # (eco, package) -> {version key -> ((pkg, (intro, fixed)), ...)}
        self.yanked = {}           # (eco, package) -> set of yanked version keys
        self.advisories = {}       # advisory_id -> Advisory
        self.adv_by_pkg = {}       # package -> [advisory ids]
        self.hits = {}             # package -> {version -> [advisory ids whose ranges hold it]}
        # The same by the text a version was released as. A crane version key is a long
        # nested tuple and Python does not keep a tuple's hash, so hot scans look up by
        # text (strings keep their hash). The id lists are shared with `hits`.
        self.by_text = {}          # package -> {text as released -> that text object}
        self.hits_t = {}           # package -> {text as released -> [advisory ids]}
        # dep -> {package -> {adv_id -> opened_day}}. An open exposure's version is the
        # deployment's current text for the package; its fix-by follows from opened_day
        # and the advisory's severity, which never changes (§9).
        self.open = {d: {} for d in self.deployments}
        # dep -> closed exposures (history.Closed), by advisory and package index
        self.closed = {d: Closed() for d in self.deployments}
        self.day_pos = Days()      # days that opened or closed exposures -> positions (R8)
        self.adv_list = []         # advisory index -> advisory id
        self.adv_pos = {}          # advisory id -> index
        self.pkg_list = []         # package index -> (eco, package)
        self.pkg_pos = {}
        self.plans = {}            # day -> plan json
        self.summary_cache = None  # GET /summary answer; cleared by every write (service.execute)
        self.past_summaries = OrderedDict()   # as_of day < max_day -> answer (cannot change)
        self.idem = {}             # (caller, key) -> (method, path, digest of canon body, status, text)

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

    # ---- feed ----------------------------------------------------------------
    def add_release(self, args):
        pkg, ver = args["package"], args["version"]
        pkg = self.pkg_key.setdefault(pkg, pkg)
        texts = self.release_text.setdefault(pkg, {})
        if ver in texts:
            raise Refusal(409, "already_released", "release already published")
        texts[ver] = args["text"]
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
        dep = self.deployments.get(args["deployment_id"])
        if dep is None or (caller.startswith("team:") and dep.team_id != caller[5:]):
            raise Refusal(404, "not_found", "unknown deployment")
        dep.add_freeze(args["from"], args["until"])
        return 201, {"freeze": {"deployment_id": dep.id, "from": args["from"],
                                "until": args["until"], "day": args["day"]}}

    def add_advisory(self, args):
        if args["advisory_id"] in self.advisories:
            raise Refusal(409, "already_exists", "advisory already exists")
        day = args["day"]
        adv = Advisory(args["advisory_id"], args["package"], args["ranges"],
                       args["raw_ranges"], args["severity"], args["likelihood"], day)
        self.advisories[adv.id] = adv
        self.adv_pos[adv.id] = len(self.adv_list)
        self.adv_list.append(adv.id)
        self.adv_by_pkg.setdefault(adv.package, []).append(adv.id)
        for v, ids in self.hits.get(adv.package, {}).items():
            if contains(adv.ranges, v):
                ids.append(adv.id)
        self.day_pos.note(day)
        for dep_id, dep in self.deployments.items():
            v = dep.packages.get(adv.package)
            if v is not None and contains(adv.ranges, v):
                self.open[dep_id].setdefault(adv.package, {})[adv.id] = day
        return 201, {"advisory": adv.to_json()}

    def flag_exploited(self, adv_id, args):
        adv = self.advisories[adv_id]
        if adv.exploited_day is not None:
            raise Refusal(409, "already_exploited", "advisory already flagged")
        adv.exploited_day = args["day"]
        return 200, {"advisory": adv.to_json()}

    # ---- scanner / ops on deployments ----------------------------------------
    def _close(self, dep_id, pkg, advs, day):
        """Record exposures of dep on pkg that stop holding on `day`."""
        closed = self.closed[dep_id]
        p = self.pkg_pos.get(pkg)
        if p is None:
            p = self.pkg_pos[pkg] = len(self.pkg_list)
            self.pkg_list.append(pkg)
        pos, dp = self.adv_pos, self.day_pos
        # one opened and closed on the same day was never open at a day's end
        closed.add_many(dp.note(day), [(dp.pos(opened), pos[a])
                                       for a, opened in advs.items() if opened < day], p)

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
        self.day_pos.note(day)
        open_dep = self.open[dep_id]
        for pkg in dep.packages.keys() - new.keys():      # no longer runs it
            gone = open_dep.pop(pkg, None)
            if gone:
                self._close(dep_id, pkg, gone, day)
        hits_t = self.hits_t
        for pkg, ver in new.items():
            old = dep.packages.get(pkg)
            if old is ver or old == ver:
                continue    # the same version (perhaps spelled differently): same exposures
            released = as_released[pkg]
            holding = hits_t.get(pkg, {}).get(released)
            if holding is None:
                holding = hits_t.setdefault(pkg, {})[released] = self.advisories_holding(pkg, ver)
            current = open_dep.get(pkg)
            if not holding:
                if current:
                    self._close(dep_id, pkg, open_dep.pop(pkg), day)
                continue
            fresh = dict.fromkeys(holding, day)
            if current:     # still held: the exposure stays open with its opened_day
                gone = current.keys() - fresh.keys()
                fresh.update(current)
                if gone:
                    for a in gone:
                        del fresh[a]
                    self._close(dep_id, pkg, {a: current[a] for a in gone}, day)
            open_dep[pkg] = fresh
        last = dep.current_scan()
        if last.packages == new and last.texts == texts:
            new, texts = last.packages, last.texts       # share an unchanged report
        record = Scan(day, new, texts)
        if new is last.packages:
            record.via = last.via
        dep.packages = new
        dep.texts = texts
        dep.last_scan_day = day
        dep.scan_days.append(day)
        dep.scans.append(record)
        return 200, Reply(dep)

    def advisories_holding(self, pkg, ver):
        """Ids of the advisories of pkg whose ranges hold ver (cached per version)."""
        by_ver = self.hits.setdefault(pkg, {})
        ids = by_ver.get(ver)
        if ids is None:
            ids = by_ver[ver] = [a for a in self.adv_by_pkg.get(pkg, ())
                                 if contains(self.advisories[a].ranges, ver)]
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

    # ---- reads ---------------------------------------------------------------
    def via_of(self, scan):
        if scan.via is None:
            scan.via = graph.via_map(scan.packages, self.requirements)
        return scan.via

    def open_at(self, dep_id, x):
        """[(adv_id, package, opened_day)] of dep's exposures open at the end of day x
        (x None: now), in advisory order."""
        items = []
        for pkg, advs in self.open[dep_id].items():
            for adv_id, opened in advs.items():
                if x is None or opened <= x:
                    items.append((adv_id, pkg, opened))
        if x is not None:
            rows = self.closed[dep_id].open_at(self.day_pos.last_at_most(x))
            if rows is not None:
                advs, pkgs, days = self.adv_list, self.pkg_list, self.day_pos.days
                for _c, opened, a, p in rows.tolist():
                    items.append((advs[a], pkgs[p], days[opened]))
        items.sort()
        return items

    def exposure_json(self, dep_id, adv_id, pkg, opened, scan, day):
        """scan: the deployment's scan at the read's day; day: that day."""
        adv = self.advisories[adv_id]
        fix_by = fix_by_for(opened, adv.severity)
        return {
            "deployment_id": dep_id, "advisory_id": adv_id,
            "ecosystem": pkg[0], "package": pkg[1],
            "version": scan.texts[pkg], "via": list(self.via_of(scan).get(pkg, ())),
            "opened_day": opened, "fix_by": fix_by,
            "exploited": adv.exploited_day is not None and adv.exploited_day <= day,
            "overdue": day > fix_by,
        }

    def list_exposures(self, dep_ids, after, limit, ecosystem=None, as_of=None):
        """dep_ids: sorted deployment ids to scan; after: (dep, adv) or None;
        ecosystem: only exposures of packages in it (None: every ecosystem);
        as_of: the end of that day (None: now)."""
        day = self.max_day if as_of is None else as_of
        out = []
        start = 0
        if after is not None:
            start = bisect_left(dep_ids, after[0])
        for dep_id in dep_ids[start:]:
            dep = self.deployments[dep_id]
            scan = dep.current_scan() if as_of is None else dep.scan_at(as_of)
            for adv_id, pkg, opened in self.open_at(dep_id, as_of):
                if ecosystem is not None and pkg[0] != ecosystem:
                    continue
                if after is not None and (dep_id, adv_id) <= after:
                    continue
                if len(out) == limit:
                    return out, True
                out.append(self.exposure_json(dep_id, adv_id, pkg, opened, scan, day))
        return out, False

    def weight(self, dep, adv, opened, d):
        w = dep.criticality * adv.severity
        if adv.exploited_day is not None and adv.exploited_day <= d:
            w *= 10
        if d > fix_by_for(opened, adv.severity):
            w *= 5
        return w

    def summary(self, as_of=None):
        if as_of is None or as_of == self.max_day:
            if self.summary_cache is None:
                self.summary_cache = self._summary(None)
            return dict(self.summary_cache)
        got = self.past_summaries.get(as_of)   # a past day's end cannot change any more
        if got is None:
            got = self.past_summaries[as_of] = self._summary(as_of)
            if len(self.past_summaries) > PAST_SUMMARIES:
                self.past_summaries.popitem(last=False)
        return dict(got)

    def _summary(self, as_of):
        d = self.max_day if as_of is None else as_of
        total = overdue = exploited = risk = 0
        if as_of is not None and self.adv_list:
            # exact for days of any size (R8): only positions and small numbers go to numpy
            advs = [self.advisories[a] for a in self.adv_list]
            sev = np.array([a.severity for a in advs], dtype=np.int64)
            hot_adv = np.array([a.exploited_day is not None and a.exploited_day <= d
                                for a in advs], dtype=bool)
            fix_days = fix_days_of(sev)
            # opened + f < d exactly when opened's position is below the first day >= d - f
            late_below = np.zeros(sev.shape, dtype=np.int64)
            for f in FIX_CHOICES:
                late_below[fix_days == f] = self.day_pos.first_at_least(d - f)
            xi = self.day_pos.last_at_most(d)
        for dep_id in self.dep_order:
            dep = self.deployments[dep_id]
            crit = dep.criticality if as_of is None else dep.attrs_at(as_of)[0]
            for advs in self.open[dep_id].values():
                for adv_id, opened in advs.items():
                    if opened > d:
                        continue
                    adv = self.advisories[adv_id]
                    total += 1
                    w = crit * adv.severity
                    if d > fix_by_for(opened, adv.severity):
                        overdue += 1
                        w *= 5
                    if adv.exploited_day is not None and adv.exploited_day <= d:
                        exploited += 1
                        w *= 10
                    risk += w
            if as_of is None or not self.adv_list:
                continue      # no advisory yet: nothing has closed
            rows = self.closed[dep_id].open_at(xi)
            if rows is None or not len(rows):
                continue
            a = rows[:, 2]
            late = rows[:, 1] < late_below[a]
            hot = hot_adv[a]
            w = crit * sev[a] * np.where(late, 5, 1) * np.where(hot, 10, 1)
            total += len(rows)
            overdue += int(late.sum())
            exploited += int(hot.sum())
            risk += int(w.sum())
        return {"day": d, "open_exposures": total, "overdue": overdue,
                "exploited_open": exploited, "risk": risk}
