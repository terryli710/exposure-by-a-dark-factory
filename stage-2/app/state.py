"""In-memory domain state and its deterministic operations (spec §4-§11).

Every mutating operation is a pure function of (state, request): the durable log
replays requests through the same functions to rebuild the state.
"""
from bisect import bisect_left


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


class Deployment:
    __slots__ = ("id", "team_id", "criticality", "windows", "packages", "texts",
                 "last_scan_day", "freezes")

    def __init__(self, dep_id, team_id, criticality, windows):
        self.id = dep_id
        self.team_id = team_id
        self.criticality = criticality
        self.windows = list(windows)
        self.packages = {}  # (ecosystem, package) -> version key
        self.texts = {}     # (ecosystem, package) -> version text as the latest scan wrote it
        self.last_scan_day = None
        self.freezes = []   # (from, until) days

    def frozen(self, day):
        return any(a <= day <= b for a, b in self.freezes)

    def to_json(self):
        return {
            "deployment_id": self.id,
            "team_id": self.team_id,
            "criticality": self.criticality,
            "windows": list(self.windows),
            "packages": [{"ecosystem": p[0], "package": p[1], "version": self.texts[p]}
                         for p in sorted(self.packages)],
            "last_scan_day": self.last_scan_day,
        }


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


class Exposure:
    __slots__ = ("version", "opened_day", "fix_by")

    def __init__(self, version, opened_day, fix_by):
        self.version = version
        self.opened_day = opened_day
        self.fix_by = fix_by


class State:
    def __init__(self, reset_body):
        """reset_body is an already validated §4 reset document."""
        self.max_day = 0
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
        self.yanked = {}           # (eco, package) -> set of yanked version keys
        self.advisories = {}       # advisory_id -> Advisory
        self.adv_by_pkg = {}       # package -> [advisory ids]
        self.hits = {}             # package -> {version -> [advisory ids whose ranges hold it]}
        self.open = {d: {} for d in self.deployments}  # dep -> {package -> {adv_id -> Exposure}}
        self.plans = {}            # day -> plan json
        self.summary_cache = None  # GET /summary answer; cleared by every write (service.execute)
        self.idem = {}             # (caller, key) -> (method, path, canon body, status, body)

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
        texts = self.release_text.setdefault(pkg, {})
        if ver in texts:
            raise Refusal(409, "already_released", "release already published")
        texts[ver] = args["text"]
        lst = self.releases.setdefault(pkg, [])
        lst.insert(bisect_left(lst, ver), ver)
        return 201, {"release": {"ecosystem": pkg[0], "package": pkg[1],
                                 "version": args["text"], "day": args["day"]}}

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
        dep.freezes.append((args["from"], args["until"]))
        return 201, {"freeze": {"deployment_id": dep.id, "from": args["from"],
                                "until": args["until"], "day": args["day"]}}

    def add_advisory(self, args):
        if args["advisory_id"] in self.advisories:
            raise Refusal(409, "already_exists", "advisory already exists")
        day = args["day"]
        adv = Advisory(args["advisory_id"], args["package"], args["ranges"],
                       args["raw_ranges"], args["severity"], args["likelihood"], day)
        self.advisories[adv.id] = adv
        self.adv_by_pkg.setdefault(adv.package, []).append(adv.id)
        for v, ids in self.hits.get(adv.package, {}).items():
            if contains(adv.ranges, v):
                ids.append(adv.id)
        for dep_id, dep in self.deployments.items():
            v = dep.packages.get(adv.package)
            if v is not None and contains(adv.ranges, v):
                self.open[dep_id].setdefault(adv.package, {})[adv.id] = Exposure(
                    dep.texts[adv.package], day, fix_by_for(day, adv.severity))
        return 201, {"advisory": adv.to_json()}

    def flag_exploited(self, adv_id, args):
        adv = self.advisories[adv_id]
        if adv.exploited_day is not None:
            raise Refusal(409, "already_exploited", "advisory already flagged")
        adv.exploited_day = args["day"]
        return 200, {"advisory": adv.to_json()}

    # ---- scanner / ops on deployments ----------------------------------------
    def scan(self, dep_id, args):
        for pkg, (ver, text) in args["packages"].items():
            if not self.is_released(pkg, ver):
                raise Refusal(409, "unknown_release", f"{pkg[1]} {text} is not released")
        dep = self.deployments[dep_id]
        day = args["day"]
        new = {pkg: kt[0] for pkg, kt in args["packages"].items()}
        open_dep = self.open[dep_id]
        for pkg in set(dep.packages) | set(new):
            ver = new.get(pkg)
            current = open_dep.get(pkg, {})
            if ver is None:
                open_dep.pop(pkg, None)
                continue
            text = args["packages"][pkg][1]
            if dep.packages.get(pkg) == ver:
                # the same version (perhaps spelled differently): same exposures
                for exp in current.values():
                    exp.version = text
                continue
            nxt = {}
            for adv_id in self.advisories_holding(pkg, ver):
                exp = current.get(adv_id)
                if exp is None:
                    exp = Exposure(text, day, fix_by_for(day, self.advisories[adv_id].severity))
                else:
                    exp.version = text
                nxt[adv_id] = exp
            if nxt:
                open_dep[pkg] = nxt
            else:
                open_dep.pop(pkg, None)
        dep.packages = new
        dep.texts = {pkg: kt[1] for pkg, kt in args["packages"].items()}
        dep.last_scan_day = day
        return 200, {"deployment": dep.to_json()}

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
    def exposure_json(self, dep_id, adv_id, exp):
        adv = self.advisories[adv_id]
        return {
            "deployment_id": dep_id, "advisory_id": adv_id,
            "ecosystem": adv.package[0], "package": adv.package[1],
            "version": exp.version, "opened_day": exp.opened_day,
            "fix_by": exp.fix_by, "exploited": adv.exploited_day is not None,
            "overdue": self.max_day > exp.fix_by,
        }

    def list_exposures(self, dep_ids, after, limit, ecosystem=None):
        """dep_ids: sorted deployment ids to scan; after: (dep, adv) or None;
        ecosystem: only exposures of packages in it (None: every ecosystem)."""
        out = []
        start = 0
        if after is not None:
            start = bisect_left(dep_ids, after[0])
        for dep_id in dep_ids[start:]:
            items = []
            for pkg, pkg_map in self.open[dep_id].items():
                if ecosystem is None or pkg[0] == ecosystem:
                    items.extend(pkg_map.items())
            items.sort(key=lambda kv: kv[0])
            for adv_id, exp in items:
                if after is not None and (dep_id, adv_id) <= after:
                    continue
                if len(out) == limit:
                    return out, True
                out.append(self.exposure_json(dep_id, adv_id, exp))
        return out, False

    def weight(self, dep, adv, exp, d):
        w = dep.criticality * adv.severity
        if adv.exploited_day is not None and adv.exploited_day <= d:
            w *= 10
        if d > exp.fix_by:
            w *= 5
        return w

    def summary(self):
        if self.summary_cache is None:
            self.summary_cache = self._summary()
        return dict(self.summary_cache)

    def _summary(self):
        d = self.max_day
        total = overdue = exploited = risk = 0
        for dep_id, pkgs in self.open.items():
            dep = self.deployments[dep_id]
            for advs in pkgs.values():
                for adv_id, exp in advs.items():
                    adv = self.advisories[adv_id]
                    total += 1
                    if d > exp.fix_by:
                        overdue += 1
                    if adv.exploited_day is not None:
                        exploited += 1
                    risk += self.weight(dep, adv, exp, d)
        return {"day": d, "open_exposures": total, "overdue": overdue,
                "exploited_open": exploited, "risk": risk}
