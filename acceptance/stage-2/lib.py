"""Shared helpers for the stage-2 black-box acceptance suite (HTTP only).

Contains: an HTTP client wrapper, a default world, and a reference model of the
specification used only as an oracle for answers (exposures, summary, plan rules).
"""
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
    def release(self, pkg, ver, day, eco=None, **kw):
        b = {"package": pkg, "version": ver, "day": day}
        if eco is not None:
            b["ecosystem"] = eco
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

    def summary(self):
        r = self.get("/summary", OPS)
        assert r.status_code == 200, r.text
        return r.json()

    def exposures_all(self, token=OPS, limit=500, deployment_id=None, ecosystem=None):
        out, after = [], None
        while True:
            p = {"limit": limit}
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


class Model:
    """Oracle of the specification's observable state (stage-1 §1-§11 with stage-2 changes)."""

    def __init__(self, w):
        self.deps = {d["deployment_id"]: dict(d) for d in w["deployments"]}
        self.team_of = {d["deployment_id"]: d["team_id"] for d in w["deployments"]}
        self.runs = {d: {} for d in self.deps}   # dep -> {pkey: version text}
        self.releases = {}          # pkey -> set of version texts as released
        self.yanked = {}            # pkey -> set of version texts (as released) yanked
        self.freezes = {d: [] for d in self.deps}
        self.adv = {}               # aid -> dict
        self.apk = {}               # aid -> pkey
        self.open = {}              # (dep, aid) -> exposure dict
        self.day = 0

    def _touch(self, day):
        self.day = max(self.day, day)

    def release(self, pkg, ver, day, eco="plain"):
        self.releases.setdefault(pkey(eco, pkg) if not isinstance(pkg, tuple) else pkg, set()).add(ver)
        self._touch(day)

    def released_as(self, pk, ver):
        """The release text that is the same version as `ver`, or None."""
        e = eco_of(pk)
        k = versions.key(e, ver)
        for r in self.releases.get(pk, ()):
            if versions.key(e, r) == k:
                return r
        return None

    def yank(self, pkg, ver, day, eco="plain"):
        pk = pkey(eco, pkg) if not isinstance(pkg, tuple) else pkg
        r = self.released_as(pk, ver)
        assert r is not None
        self.yanked.setdefault(pk, set()).add(r)
        self._touch(day)
        return r

    def freeze(self, dep, frm, until, day):
        self.freezes[dep].append((frm, until))
        self._touch(day)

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
        pk = pkey(eco, pkg) if not isinstance(pkg, tuple) else pkg
        self.adv[aid] = {"advisory_id": aid, "ecosystem": eco_of(pk), "package": name_of(pk), "ranges": ranges,
                         "severity": sev, "likelihood": lik, "published_day": day, "exploited_day": None}
        self.apk[aid] = pk
        self._touch(day)
        for d in self.deps:
            self._recompute(d, aid, day)

    def exploited(self, aid, day):
        self.adv[aid]["exploited_day"] = day
        self._touch(day)

    def scan(self, dep, pkgs, day):
        self.runs[dep] = dict(pkgs)
        self._touch(day)
        for aid in self.adv:
            self._recompute(dep, aid, day)

    def change(self, dep, day, **f):
        self.deps[dep].update(f)
        self._touch(day)

    def packages_record(self, dep):
        rows = [{"ecosystem": eco_of(pk), "package": name_of(pk), "version": v} for pk, v in self.runs[dep].items()]
        return sorted(rows, key=lambda r: (r["ecosystem"], r["package"]))

    def exposures(self, team=None, ecosystem=None):
        out = []
        for (d, a), e in sorted(self.open.items()):
            if team is not None and self.team_of[d] != team:
                continue
            if ecosystem is not None and e["ecosystem"] != ecosystem:
                continue
            x = dict(e)
            x["exploited"] = self.adv[a]["exploited_day"] is not None
            x["overdue"] = self.day > e["fix_by"]
            out.append(x)
        return out

    def weight(self, e, d):
        a = self.adv[e["advisory_id"]]
        w = self.deps[e["deployment_id"]]["criticality"] * a["severity"]
        if a["exploited_day"] is not None and a["exploited_day"] <= d:
            w *= 10
        if d > e["fix_by"]:
            w *= 5
        return w

    def summary(self):
        ex = self.exposures()
        return {"day": self.day, "open_exposures": len(ex),
                "overdue": sum(1 for e in ex if e["overdue"]),
                "exploited_open": sum(1 for e in ex if e["exploited"]),
                "risk": sum(self.weight(e, self.day) for e in ex)}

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

    def check_plan(self, day, slots, upgrades):
        """Rules 3 and 4 of §1 as changed by stage 2 (slots, yanks, freezes) for an accepted (201) plan,
        which also raises the highest accepted day (§3). Returns list of violations."""
        self._touch(day)
        bad = []
        seen = set()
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
        if bad:
            return bad
        used = self.slots_used(upgrades)
        if used > slots:
            bad.append("upgrades take %d slots, more than %d" % (used, slots))
        if used < slots:
            for (d, a), ex in self.open.items():
                pk = self.apk[a]
                if day % 7 not in self.deps[d]["windows"] or self.frozen(d, day) or (d, pk) in seen:
                    continue
                e = eco_of(pk)
                cur = versions.key(e, self.runs[d][pk])
                for v in self.allowed_targets(pk):
                    if versions.key(e, v) > cur and not versions.in_ranges(e, v, self.adv[a]["ranges"]):
                        bad.append("rule 4: %d < %d slots but %s on %s could go to %s closing %s"
                                   % (used, slots, pk, d, v, a))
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
