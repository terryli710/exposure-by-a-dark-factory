"""Shared helpers for the stage-3 black-box acceptance suite (HTTP only).

Contains: an HTTP client wrapper, a default world, and a reference model of the
specification used only as an oracle for answers (exposures, summary, plan rules).
"""
import copy
import itertools
import json
import os
import subprocess
import time
import uuid

import httpx

import versions

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:18300")
CONTAINER = os.environ.get("CONTAINER", "")

FEED, SCAN, OPS = "feed-tok", "scan-tok", "ops-tok"
T1, T2 = "team1-tok", "team2-tok"

_key_counter = itertools.count()


def new_key():
    return "k%d-%s" % (next(_key_counter), uuid.uuid4().hex[:8])


AUTO = object()


class Api:
    def __init__(self, base=BASE, timeout=15.0):
        self.c = httpx.Client(base_url=base, timeout=timeout)

    def close(self):
        self.c.close()

    def call(self, method, path, token=None, body=AUTO, key=AUTO, raw=None,
             headers=None, params=None):
        h = {}
        if token is not None:
            h["Authorization"] = "Bearer " + token
        if key is AUTO:
            if method == "POST" and not path.startswith("/_test/"):
                h["Idempotency-Key"] = new_key()
        elif key is not None:
            h["Idempotency-Key"] = key
        if headers:
            h.update(headers)
        kw = {}
        if raw is not None:
            kw["content"] = raw
            h.setdefault("Content-Type", "application/json")
        elif body is not AUTO:
            kw["content"] = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        return self.c.request(method, path, headers=h, params=params, **kw)

    def get(self, path, token=None, **kw):
        return self.call("GET", path, token, **kw)

    def post(self, path, token=None, body=None, **kw):
        return self.call("POST", path, token, body=body, **kw)

    # convenience writers -------------------------------------------------
    def release(self, pkg, ver, day, eco=None, requires=None, **kw):
        b = {"package": pkg, "version": ver, "day": day}
        if eco is not None:
            b["ecosystem"] = eco
        if requires is not None:
            b["requires"] = requires
        return self.post("/releases", FEED, b, **kw)

    def advisory(self, aid, pkg, ranges, sev, day, lik=100, eco=None, **kw):
        b = {"advisory_id": aid, "package": pkg, "ranges": ranges, "severity": sev, "likelihood": lik, "day": day}
        if eco is not None:
            b["ecosystem"] = eco
        return self.post("/advisories", FEED, b, **kw)

    def exploited(self, aid, day, **kw):
        return self.post("/advisories/%s/exploited" % aid, FEED, {"day": day}, **kw)

    def scan(self, dep, pkgs, day, **kw):
        """pkgs: a list of entries, or a dict {package key: version} (bare name = plain, (eco, name) otherwise)."""
        if isinstance(pkgs, dict):
            out = []
            for p, v in pkgs.items():
                if isinstance(p, tuple):
                    out.append({"ecosystem": p[0], "package": p[1], "version": v})
                else:
                    out.append({"package": p, "version": v})
            pkgs = out
        return self.post("/deployments/%s/scans" % dep, SCAN, {"day": day, "packages": pkgs}, **kw)

    def yank(self, pkg, ver, day, eco=None, token=FEED, **kw):
        b = {"package": pkg, "version": ver, "day": day}
        if eco is not None:
            b["ecosystem"] = eco
        return self.post("/yanks", token, b, **kw)

    def freeze(self, dep, frm, until, day, token=OPS, **kw):
        return self.post("/freezes", token, {"deployment_id": dep, "from": frm, "until": until, "day": day}, **kw)

    def change(self, dep, day, token=OPS, **fields):
        b = {"day": day}
        b.update(fields)
        return self.post("/deployments/%s/changes" % dep, token, b)

    def plan(self, day, slots, **kw):
        return self.post("/plans", OPS, {"day": day, "slots": slots}, **kw)

    def summary(self, as_of=None):
        r = self.get("/summary", OPS, params=None if as_of is None else {"as_of": as_of})
        assert r.status_code == 200, r.text
        return r.json()

    def deployment(self, dep, as_of=None, token=OPS):
        r = self.get("/deployments/" + dep, token, params=None if as_of is None else {"as_of": as_of})
        assert r.status_code == 200, r.text
        return r.json()["deployment"]

    def exposures_all(self, token=OPS, limit=500, deployment_id=None, ecosystem=None, as_of=None):
        out, after = [], None
        while True:
            p = {"limit": limit}
            if as_of is not None:
                p["as_of"] = as_of
            if after:
                p["after"] = after
            if deployment_id:
                p["deployment_id"] = deployment_id
            if ecosystem is not None:
                p["ecosystem"] = ecosystem
            r = self.get("/exposures", token, params=p)
            assert r.status_code == 200, r.text
            j = r.json()
            out += j["exposures"]
            if not j["has_more"]:
                return out
            assert j["exposures"], "has_more true with an empty page"
            last = j["exposures"][-1]
            after = last["deployment_id"] + "/" + last["advisory_id"]

    def reset(self, world):
        r = self.post("/_test/reset", None, world, key=None)
        assert r.status_code == 204, (r.status_code, r.text)


def ok(r, status=None):
    if status is None:
        assert r.status_code in (200, 201), (r.status_code, r.text)
    else:
        assert r.status_code == status, (r.status_code, r.text)
    return r.json()


def err(r, status, code):
    assert r.status_code == status, "expected %d %s, got %d %s" % (status, code, r.status_code, r.text)
    j = r.json()
    assert isinstance(j, dict) and isinstance(j.get("error"), dict), r.text
    assert j["error"].get("code") == code, "expected code %s, got %s" % (code, r.text)
    assert isinstance(j["error"].get("message"), str), r.text


def world(teams=None, deps=None):
    """Default world: t1 owns d1,d2; t2 owns d3."""
    teams = teams or [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}]
    deps = deps or [
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
        {"deployment_id": "d2", "team_id": "t1", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
        {"deployment_id": "d3", "team_id": "t2", "criticality": 5, "windows": [1]},
    ]
    return {"teams": teams, "deployments": deps,
            "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}


def vkey(v):
    return tuple(int(x) for x in v.split("."))


def eco_of(pk):
    """A package key is a bare name for `plain` (as in stage 1) or a tuple (ecosystem, name)."""
    return pk[0] if isinstance(pk, tuple) else "plain"


def name_of(pk):
    return pk[1] if isinstance(pk, tuple) else pk


def pkey(eco, name):
    return name if eco in (None, "plain") else (eco, name)


def in_range(v, r, eco="plain"):
    return versions.in_range(eco, v, r)


def in_ranges(v, ranges, eco="plain"):
    return versions.in_ranges(eco, v, ranges)


def fix_by(opened, sev):
    if sev >= 90:
        return opened + 7
    if sev >= 70:
        return opened + 30
    if sev >= 40:
        return opened + 90
    return opened + 180


def plain_rec(x):
    """Expected stage-2 shape of a stage-1 record: every object naming a package carries its ecosystem."""
    if isinstance(x, list):
        return [plain_rec(i) for i in x]
    if isinstance(x, dict):
        y = {k: plain_rec(v) for k, v in x.items()}
        if "package" in y and "ecosystem" not in y:
            y = dict(y)
            y["ecosystem"] = "plain"
        return y
    return x


class _Snap:
    """The observable state at the end of one day (stage 3 "Reading the past")."""

    def __init__(self, m):
        self.deps = {d: dict(x) for d, x in m.deps.items()}
        self.runs = {d: dict(x) for d, x in m.runs.items()}
        self.open = {k: dict(e) for k, e in m.open.items()}
        self.expl = {a: x["exploited_day"] for a, x in m.adv.items()}
        self.last_scan = dict(m.last_scan)


class Model:
    """Oracle of the specification's observable state (stage-1 §1-§11 with stage-2 and stage-3 changes).
    history: True keeps the state at the end of every day (for as_of), False none, a set keeps those days."""

    def __init__(self, w, history=True):
        self.deps = {d["deployment_id"]: dict(d) for d in w["deployments"]}
        self.team_of = {d["deployment_id"]: d["team_id"] for d in w["deployments"]}
        self.runs = {d: {} for d in self.deps}   # dep -> {pkey: version text}
        self.last_scan = {d: None for d in self.deps}
        self.releases = {}          # pkey -> set of version texts as released
        self.req = {}               # (pkey, text as released) -> requires list as published
        self.rel_index = {}         # pkey -> {version key: text as released}
        self.any_req = False
        self.rel_day = {}           # (pkey, text as released) -> day of the release
        self.yanked = {}            # pkey -> set of version texts (as released) yanked
        self.freezes = {d: [] for d in self.deps}
        self.adv = {}               # aid -> dict
        self.apk = {}               # aid -> pkey
        self.open = {}              # (dep, aid) -> exposure dict (without via, exploited, overdue)
        self.day = 0
        self.history = history
        self.snaps = {}             # day -> _Snap at the end of that day
        self.floor = 0              # as_of must be at least this (stage-3 "Upgrades")

    def _touch(self, day):
        """Called before a state change (or a plan) with that request's day."""
        if day > self.day:
            if self.history is True or (self.history and self.day in self.history):
                self.snaps[self.day] = _Snap(self)
            self.day = day

    # writes -------------------------------------------------------------
    def release(self, pkg, ver, day, eco="plain", requires=None):
        self._touch(day)
        pk = pkey(eco, pkg) if not isinstance(pkg, tuple) else pkg
        self.releases.setdefault(pk, set()).add(ver)
        self.rel_index.setdefault(pk, {})[versions.key(eco_of(pk), ver)] = ver
        self.req[(pk, ver)] = list(requires or [])
        self.rel_day[(pk, ver)] = day
        if requires:
            self.any_req = True

    def released_as(self, pk, ver):
        """The release text that is the same version as `ver`, or None."""
        return self.rel_index.get(pk, {}).get(versions.key(eco_of(pk), ver))

    def requires(self, pk, ver, upto=None):
        """The requirements of the release that is the same version as `ver` (stage 3 "Requirements"); with `upto`,
        only a release published by the end of that day counts (reading the past)."""
        if not self.any_req:
            return []
        r = self.released_as(pk, ver)
        if r is None or (upto is not None and self.rel_day[(pk, r)] > upto):
            return []
        return self.req.get((pk, r), [])

    def yank(self, pkg, ver, day, eco="plain"):
        self._touch(day)
        pk = pkey(eco, pkg) if not isinstance(pkg, tuple) else pkg
        r = self.released_as(pk, ver)
        assert r is not None
        self.yanked.setdefault(pk, set()).add(r)
        return r

    def freeze(self, dep, frm, until, day):
        self._touch(day)
        self.freezes[dep].append((frm, until))

    def frozen(self, dep, day):
        return any(f <= day <= u for f, u in self.freezes[dep])

    def _recompute(self, dep, aid, day):
        a = self.adv[aid]
        pk = self.apk[aid]
        v = self.runs[dep].get(pk)
        holds = v is not None and versions.in_ranges(eco_of(pk), v, a["ranges"])
        k = (dep, aid)
        if holds:
            if k in self.open:
                self.open[k]["version"] = v
            else:
                self.open[k] = {"deployment_id": dep, "advisory_id": aid, "ecosystem": eco_of(pk),
                                "package": name_of(pk), "version": v, "opened_day": day,
                                "fix_by": fix_by(day, a["severity"])}
        else:
            self.open.pop(k, None)

    def advisory(self, aid, pkg, ranges, sev, day, lik=100, eco="plain"):
        self._touch(day)
        pk = pkey(eco, pkg) if not isinstance(pkg, tuple) else pkg
        self.adv[aid] = {"advisory_id": aid, "ecosystem": eco_of(pk), "package": name_of(pk), "ranges": ranges,
                         "severity": sev, "likelihood": lik, "published_day": day, "exploited_day": None,
                         "amended_day": None, "withdrawn_day": None}
        self.apk[aid] = pk
        for d in self.deps:
            self._recompute(d, aid, day)

    def exploited(self, aid, day):
        self._touch(day)
        self.adv[aid]["exploited_day"] = day

    def scan(self, dep, pkgs, day):
        unknown = [(pk, v) for pk, v in dict(pkgs).items() if self.released_as(pk, v) is None]
        assert not unknown, "TEST BUG, not a finding: the oracle was given a scan of unreleased %r" % unknown[:3]
        self._touch(day)
        self.runs[dep] = dict(pkgs)
        self.last_scan[dep] = day
        for aid in self.adv:
            self._recompute(dep, aid, day)

    def change(self, dep, day, **f):
        self._touch(day)
        self.deps[dep].update(f)

    # reads --------------------------------------------------------------
    def _state(self, as_of):
        """(state, day the reads are worked out for)."""
        if as_of is None or as_of >= self.day:
            return self, (self.day if as_of is None else as_of)
        keys = [k for k in self.snaps if k <= as_of]
        assert keys, "oracle has no history for day %d" % as_of
        return self.snaps[max(keys)], as_of

    def via(self, runs, pk, upto=None):
        """stage 3 "Top-level packages": top-level packages reaching pk through requirements between packages run."""
        e = eco_of(pk)
        edges = {}
        for p, v in runs.items():
            out = []
            for r in self.requires(p, v, upto):
                q = pkey(eco_of(p), r["package"])
                if q in runs:
                    out.append(q)
            edges[p] = out
        required = {q for qs in edges.values() for q in qs}
        top = [p for p in runs if p not in required]
        hits = set()
        for t in top:
            if eco_of(t) != e:
                continue
            seen, todo = {t}, [t]
            while todo:
                x = todo.pop()
                for q in edges[x]:
                    if q not in seen:
                        seen.add(q)
                        todo.append(q)
            if pk in seen:
                hits.add(name_of(t))
        return sorted(hits)

    def packages_record(self, dep, as_of=None):
        st, _ = self._state(as_of)
        rows = [{"ecosystem": eco_of(pk), "package": name_of(pk), "version": v} for pk, v in st.runs[dep].items()]
        return sorted(rows, key=lambda r: (r["ecosystem"], r["package"]))

    def deployment_record(self, dep, as_of=None):
        st, _ = self._state(as_of)
        x = st.deps[dep]
        return {"deployment_id": dep, "team_id": x["team_id"], "criticality": x["criticality"],
                "windows": x["windows"], "packages": self.packages_record(dep, as_of),
                "last_scan_day": st.last_scan[dep]}

    def _exploited_day(self, st, aid):
        return st.expl[aid] if isinstance(st, _Snap) else self.adv[aid]["exploited_day"]

    def exposures(self, team=None, ecosystem=None, as_of=None):
        st, day = self._state(as_of)
        out = []
        vias = {}
        for (d, a), e in sorted(st.open.items()):
            if team is not None and self.team_of[d] != team:
                continue
            if ecosystem is not None and e["ecosystem"] != ecosystem:
                continue
            x = dict(e)
            pk = self.apk[a]
            if not self.any_req:
                x["via"] = [name_of(pk)]          # nothing requires anything: every package is top-level
            else:
                if (d, pk) not in vias:
                    vias[(d, pk)] = self.via(st.runs[d], pk, day)
                x["via"] = vias[(d, pk)]
            xd = self._exploited_day(st, a)
            x["exploited"] = xd is not None and xd <= day
            x["overdue"] = day > e["fix_by"]
            x["accepted_until"] = None        # stage 4: no acceptances in the carried tests
            out.append(x)
        return out

    def weight(self, e, d, st=None):
        st = st or self
        a = self.adv[e["advisory_id"]]
        w = st.deps[e["deployment_id"]]["criticality"] * a["severity"]
        xd = self._exploited_day(st, e["advisory_id"])
        if xd is not None and xd <= d:
            w *= 10
        if d > e["fix_by"]:
            w *= 5
        return w

    def summary(self, as_of=None):
        st, day = self._state(as_of)
        ex = self.exposures(as_of=as_of)
        return {"day": day, "open_exposures": len(ex),
                "overdue": sum(1 for e in ex if e["overdue"]),
                "exploited_open": sum(1 for e in ex if e["exploited"]),
                "risk": sum(self.weight(e, day, st) for e in ex)}

    # plans --------------------------------------------------------------
    def slots_used(self, upgrades):
        """stage-2 Plans: one slot per plain upgrade; one per (ecosystem, package, same version) otherwise."""
        groups, n = set(), 0
        for u in upgrades:
            e = u.get("ecosystem", "plain")
            if e == "plain":
                n += 1
            else:
                groups.add((e, u["package"], versions.key(e, u["version"])))
        return n + len(groups)

    def allowed_targets(self, pk):
        """Released, not yanked versions of a package (texts as released)."""
        return self.releases.get(pk, set()) - self.yanked.get(pk, set())

    def req_ok(self, runs_after, upgraded):
        """stage-3 rule 3: after the deployment's upgrades are carried out together, every requirement of an
        upgraded package holds, and so does every requirement on an upgraded package."""
        for p, v in runs_after.items():
            e = eco_of(p)
            for r in self.requires(p, v):
                q = pkey(e, r["package"])
                if p in upgraded or q in upgraded:
                    have = runs_after.get(q)
                    if have is None or not versions.in_range(e, have, r["range"]):
                        return False
        return True

    def _closing_set(self, d, day, slots, upgrades, mine):
        """A set of upgrades of deployment d that rule 3 allows to be added to the plan together and that closes
        an open exposure (stage-3 rule 4), or None. Exhaustive: tests keep deployments small."""
        runs = self.runs[d]
        cand = [pk for pk in sorted(runs, key=str) if pk not in mine]
        targets = [pk for (dd, a), _ in self.open.items() if dd == d for pk in [self.apk[a]] if pk in cand]
        if not targets:
            return None
        opts = []
        for pk in cand:
            e = eco_of(pk)
            cur = versions.key(e, runs[pk])
            opts.append([None] + sorted((v for v in self.allowed_targets(pk) if versions.key(e, v) > cur),
                                        key=lambda v, e=e: versions.key(e, v)))
        involved = [(pk, runs[pk]) for pk in runs] + [(pk, v) for pk, o in zip(cand, opts) for v in o[1:]]
        if not any(self.requires(pk, v) for pk, v in involved):
            # nothing involved requires anything: a closing set exists exactly when a single upgrade closes
            combos = (tuple(v if j == i else None for j in range(len(cand)))
                      for i, o in enumerate(opts) for v in o[1:])
        else:
            n = 1
            for o in opts:
                n *= len(o)
            assert n <= 400000, "oracle search too large for deployment %s (%d)" % (d, n)
            combos = itertools.product(*opts)
        base_after = dict(runs)
        base_after.update(mine)
        for combo in combos:
            add = {pk: v for pk, v in zip(cand, combo) if v is not None}
            if not add:
                continue
            closes = any(dd == d and self.apk[a] in add and
                         not versions.in_ranges(eco_of(self.apk[a]), add[self.apk[a]], self.adv[a]["ranges"])
                         for (dd, a) in self.open)
            if not closes:
                continue
            extra = [{"deployment_id": d, "ecosystem": eco_of(pk), "package": name_of(pk), "version": v}
                     for pk, v in add.items()]
            if self.slots_used(list(upgrades) + extra) > slots:
                continue
            after = dict(base_after)
            after.update(add)
            if self.req_ok(after, set(mine) | set(add)):
                return add
        return None

    def check_plan(self, day, slots, upgrades, rule4=True):
        """Rules 3 and 4 of §1 as changed by stages 2 and 3 for an accepted (201) plan, which also raises the
        highest accepted day (§3). Returns list of violations."""
        self._touch(day)
        bad = []
        seen = set()
        mine = {}
        for u in upgrades:
            d, e, p, v = u.get("deployment_id"), u.get("ecosystem"), u.get("package"), u.get("version")
            if e not in versions.ECOSYSTEMS:
                bad.append("upgrade without a valid ecosystem: %r" % u)
                continue
            pk = pkey(e, p)
            if d not in self.deps:
                bad.append("unknown deployment %r" % u)
                continue
            if day % 7 not in self.deps[d]["windows"]:
                bad.append("deployment not in window: %r" % u)
            if self.frozen(d, day):
                bad.append("deployment frozen on the plan's day: %r" % u)
            if versions.parse(e, v) is None:
                bad.append("not a version of its ecosystem: %r" % u)
            elif pk not in self.runs[d]:
                bad.append("package not run: %r" % u)
            elif self.released_as(pk, v) is None:
                bad.append("version not released: %r" % u)
            elif self.released_as(pk, v) in self.yanked.get(pk, ()):
                bad.append("version yanked: %r" % u)
            elif not versions.key(e, v) > versions.key(e, self.runs[d][pk]):
                bad.append("version not newer: %r" % u)
            if (d, pk) in seen:
                bad.append("two upgrades for one deployment and package: %r" % u)
            seen.add((d, pk))
            mine.setdefault(d, {})[pk] = v
        if bad:
            return bad
        for d, ups in mine.items():
            after = dict(self.runs[d])
            after.update(ups)
            if not self.req_ok(after, set(ups)):
                bad.append("rule 3: a requirement of or on an upgraded package of %s does not hold after %r"
                           % (d, sorted(ups.items(), key=str)))
        used = self.slots_used(upgrades)
        if used > slots:
            bad.append("upgrades take %d slots, more than %d" % (used, slots))
        if used < slots and not bad and rule4:
            for d in sorted(self.deps):
                if day % 7 not in self.deps[d]["windows"] or self.frozen(d, day):
                    continue
                s = self._closing_set(d, day, slots, upgrades, mine.get(d, {}))
                if s is not None:
                    bad.append("rule 4: %d < %d slots but on %s the set %r could be added and closes an exposure"
                               % (used, slots, d, sorted(s.items(), key=str)))
                    if len(bad) > 5:
                        break
        return bad


def compare_state(api, m):
    got = api.exposures_all()
    exp = m.exposures()
    assert got == exp, diff_exposures(got, exp)
    assert api.summary() == m.summary()


def diff_exposures(got, exp):
    gk = {(e["deployment_id"], e["advisory_id"]): e for e in got}
    ek = {(e["deployment_id"], e["advisory_id"]): e for e in exp}
    lines = []
    for k in sorted(set(gk) | set(ek)):
        if gk.get(k) != ek.get(k):
            lines.append("%s: got %s expected %s" % (k, gk.get(k), ek.get(k)))
        if len(lines) > 10:
            break
    if not lines:
        lines.append("same set, different order")
    return "\n".join(lines)


# container control for restart tests -------------------------------------
def wait_healthy(base=BASE, limit=60.0):
    t0 = time.time()
    while time.time() - t0 < limit:
        if CONTAINER:
            st = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", CONTAINER],
                                capture_output=True, text=True, timeout=20).stdout.strip()
            if st != "true":
                raise AssertionError("container %s is not running" % CONTAINER)
        try:
            if httpx.get(base + "/health", timeout=2).status_code == 200:
                return time.time() - t0
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise AssertionError("no healthy response within %.0f s" % limit)


def hard_restart():
    """Kill the container with SIGKILL (no chance to shut down) and start it again."""
    assert CONTAINER, "CONTAINER env var required"
    subprocess.run(["docker", "kill", "-s", "KILL", CONTAINER], check=True,
                   capture_output=True, timeout=60)
    subprocess.run(["docker", "start", CONTAINER], check=True, capture_output=True, timeout=60)
    took = wait_healthy()
    assert took <= 60.0
