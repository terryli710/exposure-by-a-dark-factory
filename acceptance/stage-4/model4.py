"""Stage-4 oracle by replay (tests only; small worlds).

Every accepted request is logged with its day and its acceptance order. A read of day R, as known at the end of day K,
replays the accepted requests before the first one with a day greater than K (all of them without `known`) whose day
is at most R, ordered by (day, acceptance order) — stage-4 "Exposures over time" and "Reading what was known".
"""
import versions
from lib import ok as _ok
from lib4 import accept, amend, flag, withdraw
from lib import Model, eco_of, fix_by, name_of, pkey


def _pk(pkg, eco):
    return pkg if isinstance(pkg, tuple) else pkey(eco, pkg)


class Model4:
    def __init__(self, w):
        self.w = w
        self.team_of = {d["deployment_id"]: d["team_id"] for d in w["deployments"]}
        self.log = []               # (day, seq, kind, data)
        self.rel = Model(w, history=False)   # release table only: versions, requires, release days (for via)
        self.adv_pk = {}

    @property
    def high(self):
        return max([e[0] for e in self.log], default=0)

    def _add(self, day, kind, **data):
        self.log.append((day, len(self.log), kind, data))

    # writes (call only for accepted requests) ------------------------------------------------------------------
    def release(self, pkg, ver, day, eco="plain", requires=None):
        self.rel.release(pkg, ver, day, eco, requires)
        self._add(day, "release")

    def advisory(self, aid, pkg, ranges, sev, day, lik=100, eco="plain"):
        pk = _pk(pkg, eco)
        self.adv_pk[aid] = pk
        self._add(day, "advisory", aid=aid, pk=pk, ranges=ranges, sev=sev, lik=lik)

    def amend(self, aid, day, ranges=None, severity=None):
        self._add(day, "amend", aid=aid, ranges=ranges, sev=severity)

    def withdraw(self, aid, day):
        self._add(day, "withdraw", aid=aid)

    def exploited(self, aid, day, since=None):
        self._add(day, "exploited", aid=aid, since=day if since is None else since)

    def scan(self, dep, pkgs, day):
        pkgs = dict(pkgs)
        bad = [(p, v) for p, v in pkgs.items() if self.rel.released_as(p, v) is None]
        assert not bad, "TEST BUG, not a finding: oracle scan of unreleased %r" % bad[:3]
        self._add(day, "scan", dep=dep, runs=pkgs)

    def change(self, dep, day, **f):
        self._add(day, "change", dep=dep, f=f)

    def accept(self, dep, aid, until, day):
        self._add(day, "accept", dep=dep, aid=aid, until=until)

    def other(self, day):
        """Any other accepted request (plan, token, yank, freeze): it only raises the highest accepted day."""
        self._add(day, "other")

    # replay ----------------------------------------------------------------------------------------------------
    def _events(self, read, known):
        evs = self.log
        if known is not None:
            cut = next((i for i, e in enumerate(evs) if e[0] > known), len(evs))
            evs = evs[:cut]
        return sorted((e for e in evs if e[0] <= read), key=lambda e: (e[0], e[1]))

    def state(self, as_of=None, known=None):
        read = self.high if as_of is None else as_of
        deps = {d["deployment_id"]: {"criticality": d["criticality"], "windows": d["windows"]}
                for d in self.w["deployments"]}
        runs = {d: {} for d in deps}
        last_scan = {d: None for d in deps}
        adv = {}
        acc = []
        opened = {}

        def recompute(d, a, day):
            x = adv[a]
            v = runs[d].get(x["pk"])
            holds = (x["withdrawn_day"] is None and v is not None
                     and versions.in_ranges(eco_of(x["pk"]), v, x["ranges"]))
            if holds:
                opened.setdefault((d, a), day)
            else:
                opened.pop((d, a), None)

        for day, _, kind, x in self._events(read, known):
            if kind == "advisory":
                adv[x["aid"]] = {"pk": x["pk"], "ranges": x["ranges"], "severity": x["sev"], "likelihood": x["lik"],
                                 "published_day": day, "exploited_day": None, "amended_day": None,
                                 "withdrawn_day": None}
                for d in deps:
                    recompute(d, x["aid"], day)
            elif kind == "amend":
                a = adv[x["aid"]]
                if x["ranges"] is not None:
                    a["ranges"] = x["ranges"]
                if x["sev"] is not None:
                    a["severity"] = x["sev"]
                a["amended_day"] = day
                for d in deps:
                    recompute(d, x["aid"], day)
            elif kind == "withdraw":
                adv[x["aid"]]["withdrawn_day"] = day
                for d in deps:
                    recompute(d, x["aid"], day)
            elif kind == "exploited":
                adv[x["aid"]]["exploited_day"] = x["since"]
            elif kind == "scan":
                runs[x["dep"]] = dict(x["runs"])
                last_scan[x["dep"]] = day
                for a in adv:
                    recompute(x["dep"], a, day)
            elif kind == "change":
                deps[x["dep"]].update(x["f"])
            elif kind == "accept":
                acc.append((x["dep"], x["aid"], day, x["until"]))
        # ruling S14: a flag's exploited_day (since) is known for every day read once the flag is among the requests
        # `known` admits, also for days before the flag's own day
        pre = self.log if known is None else self.log[:next((i for i, e in enumerate(self.log) if e[0] > known),
                                                             len(self.log))]
        for _, _, kind, x in pre:
            if kind == "exploited" and x["aid"] in adv:
                adv[x["aid"]]["exploited_day"] = x["since"]
        return {"read": read, "deps": deps, "runs": runs, "last_scan": last_scan, "adv": adv, "acc": acc,
                "opened": opened}

    # reads -----------------------------------------------------------------------------------------------------
    def accepted_until(self, st, d, a, day=None):
        day = st["read"] if day is None else day
        us = [u for (dd, aa, f, u) in st["acc"] if dd == d and aa == a and f <= day <= u]
        return max(us) if us else None

    def exposures(self, team=None, ecosystem=None, as_of=None, known=None, deployment_id=None):
        st = self.state(as_of, known)
        R = st["read"]
        out = []
        for (d, a), od in sorted(st["opened"].items()):
            x = st["adv"][a]
            pk = x["pk"]
            if team is not None and self.team_of[d] != team:
                continue
            if ecosystem is not None and eco_of(pk) != ecosystem:
                continue
            if deployment_id is not None and d != deployment_id:
                continue
            fb = fix_by(od, x["severity"])
            au = self.accepted_until(st, d, a)
            out.append({"deployment_id": d, "advisory_id": a, "ecosystem": eco_of(pk), "package": name_of(pk),
                        "version": st["runs"][d][pk], "opened_day": od, "fix_by": fb,
                        "via": self.rel.via(st["runs"][d], pk, R) if self.rel.any_req else [name_of(pk)],
                        "exploited": x["exploited_day"] is not None and x["exploited_day"] <= R,
                        "overdue": au is None and R > fb, "accepted_until": au})
        return out

    def summary(self, as_of=None, known=None):
        st = self.state(as_of, known)
        R = st["read"]
        ex = self.exposures(as_of=as_of, known=known)
        risk = 0
        for e in ex:
            if e["accepted_until"] is not None:
                continue
            w = st["deps"][e["deployment_id"]]["criticality"] * st["adv"][e["advisory_id"]]["severity"]
            if e["exploited"]:
                w *= 10
            if e["overdue"]:
                w *= 5
            risk += w
        return {"day": R, "open_exposures": len(ex), "overdue": sum(1 for e in ex if e["overdue"]),
                "exploited_open": sum(1 for e in ex if e["exploited"]), "risk": risk}

    def deployment(self, dep, as_of=None):
        st = self.state(as_of)
        rows = sorted(({"ecosystem": eco_of(pk), "package": name_of(pk), "version": v}
                       for pk, v in st["runs"][dep].items()), key=lambda r: (r["ecosystem"], r["package"]))
        return {"deployment_id": dep, "team_id": self.team_of[dep], "criticality": st["deps"][dep]["criticality"],
                "windows": st["deps"][dep]["windows"], "packages": rows, "last_scan_day": st["last_scan"][dep]}

    def advisory_record(self, aid):
        st = self.state()
        x = st["adv"][aid]
        return {"advisory_id": aid, "ecosystem": eco_of(x["pk"]), "package": name_of(x["pk"]), "ranges": x["ranges"],
                "severity": x["severity"], "likelihood": x["likelihood"], "published_day": x["published_day"],
                "exploited_day": x["exploited_day"], "amended_day": x["amended_day"],
                "withdrawn_day": x["withdrawn_day"]}

    def open_now(self, d, a):
        return (d, a) in self.state()["opened"]


def compare4(api, m, as_of=None, known=None, msg=""):
    from lib import diff_exposures
    got = api.exposures_all(as_of=as_of) if known is None else exposures_known(api, as_of, known)
    exp = m.exposures(as_of=as_of, known=known)
    assert got == exp, "%s as_of=%s known=%s\n%s" % (msg, as_of, known, diff_exposures(got, exp))
    s = summary_known(api, as_of, known) if known is not None else api.summary(as_of=as_of)
    assert s == m.summary(as_of=as_of, known=known), (msg, as_of, known, s)


def exposures_known(api, as_of, known, token=None, **params):
    from lib import OPS
    out, after = [], None
    while True:
        p = dict(params, limit=500, as_of=as_of, known=known)
        if after:
            p["after"] = after
        r = api.get("/exposures", token or OPS, params=p)
        assert r.status_code == 200, r.text
        j = r.json()
        out += j["exposures"]
        if not j["has_more"]:
            return out
        after = j["exposures"][-1]["deployment_id"] + "/" + j["exposures"][-1]["advisory_id"]


def summary_known(api, as_of, known):
    from lib import OPS
    r = api.get("/summary", OPS, params={"as_of": as_of, "known": known})
    assert r.status_code == 200, r.text
    return r.json()


class W:
    """Runs each request on the service and, when accepted, on the oracle."""

    def __init__(self, api):
        self.api = api
        from lib import world
        self.w = world()
        api.reset(self.w)
        self.m = Model4(self.w)

    def rel(self, p, v, d):
        e, n = p if isinstance(p, tuple) else (None, p)
        _ok(self.api.release(n, v, d, eco=e))
        self.m.release(p, v, d)

    def adv(self, a, p, rg, sev, d):
        e, n = p if isinstance(p, tuple) else (None, p)
        _ok(self.api.advisory(a, n, rg, sev, d, eco=e))
        self.m.advisory(a, p, rg, sev, d)

    def scan(self, dep, runs, d):
        j = _ok(self.api.scan(dep, runs, d), 200)
        self.m.scan(dep, runs, d)
        return j

    def amend(self, a, d, **kw):
        _ok(amend(self.api, a, d, **kw))
        self.m.amend(a, d, **kw)

    def other(self, d):
        _ok(self.api.release("filler", "0.0.%d" % len(self.m.log), d))
        self.m.release("filler", "0.0.%d" % len(self.m.log), d)


    def withdraw(self, a, d):
        _ok(withdraw(self.api, a, d))
        self.m.withdraw(a, d)

    def flag(self, a, d, since=None):
        _ok(flag(self.api, a, d, since=since))
        self.m.exploited(a, d, since)

    def change(self, dep, d, **f):
        _ok(self.api.change(dep, d, **f))
        self.m.change(dep, d, **f)

    def accept(self, dep, a, until, d, token=None):
        j = _ok(accept(self.api, dep, a, until, d, **({} if token is None else {"token": token})))
        assert j == {"acceptance": {"deployment_id": dep, "advisory_id": a, "from": d, "until": until}}, j
        self.m.accept(dep, a, until, d)

    def all_reads(self, deps=("d1", "d2", "d3")):
        h = self.m.high
        compare4(self.api, self.m, msg="now")
        for a in range(h + 1):
            compare4(self.api, self.m, as_of=a)
            for k in range(a, h + 1):
                compare4(self.api, self.m, as_of=a, known=k)
            for dep in deps:
                assert self.api.deployment(dep, as_of=a) == self.m.deployment(dep, as_of=a), (dep, a)
        for dep in deps:
            assert self.api.deployment(dep) == self.m.deployment(dep), dep
