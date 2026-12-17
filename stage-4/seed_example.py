"""Fill a running Exposure service with a realistic example, through the public API.

    python3 stage-4/seed_example.py http://localhost:8080

It REPLACES all state (POST /_test/reset), then plays 40 days of a mid-size
fleet: 4 teams, 12 deployments, packages in all four ecosystems, advisories
(some exploited, some overdue), releases that require other packages, a yank
and a freeze; and, from stage 4, an amended advisory, a withdrawn one, a late
exploitation report (`since`), a scan the scanner delivered three days late and
two accepted risks. Standard library only.
The dashboard's ops token afterwards is printed at the end ("ops-demo").
"""
import json
import sys
import urllib.request

TEAMS = [("payments", "tok-pay"), ("warehouse", "tok-wh"), ("storefront", "tok-web"),
         ("data", "tok-data")]
DEPLOYMENTS = [  # id, team, criticality, windows
    ("pay-api-prod", "payments", 5, [2]), ("pay-api-stage", "payments", 2, [0, 2, 4]),
    ("ledger-prod", "payments", 5, [6]), ("wms-prod", "warehouse", 4, [1, 4]),
    ("scanner-gw", "warehouse", 3, [3]), ("label-svc", "warehouse", 2, [0, 3, 5]),
    ("shop-web-prod", "storefront", 4, [2, 5]), ("shop-web-stage", "storefront", 1, [0, 1, 2, 3, 4]),
    ("search-api", "storefront", 3, [1]), ("etl-nightly", "data", 3, [0, 6]),
    ("bi-reports", "data", 2, [4]), ("ml-scoring", "data", 4, [3])]
RELEASES = {  # (ecosystem, package): versions
    ("heron", "httpkit"): ["2.27.0", "2.28.1", "2.31.0", "2.32.0rc1", "2.32.0"],
    ("heron", "yamlparse"): ["5.4", "6.0", "6.0.1"],
    ("heron", "dataframe"): ["1.5.3", "2.0.0", "2.1.4", "2.2.0"],
    ("wren", "web-router"): ["4.17.1", "4.18.2", "4.19.0-rc.1", "4.19.0"],
    ("wren", "json-schema"): ["0.4.0", "0.4.1", "1.0.0"],
    ("crane", "tlscore"): ["1.1.1n-0", "1.1.1w-1", "3.0.11-1", "3.0.13-1~deb1", "3.0.13-1"],
    ("crane", "zlib-ng"): ["1:1.2.11.dfsg-2", "1:1.2.13.dfsg-1", "1:1.3.dfsg-3"],
    ("plain", "logship"): ["1.9.0", "1.10.2", "2.0.0"],
    ("plain", "authgate"): ["3.2.0", "3.4.1", "3.5.0"],
}
REQUIRES = {  # (ecosystem, package, version): [(required package, introduced, fixed)]
    ("heron", "httpkit", "2.28.1"): [("yamlparse", "5.1", "7.0")],
    ("heron", "httpkit", "2.31.0"): [("yamlparse", "5.1", "7.0")],
    ("heron", "httpkit", "2.32.0"): [("yamlparse", "6.0", "7.0")],
    ("heron", "dataframe", "2.0.0"): [("yamlparse", "5.1", None)],
    ("heron", "dataframe", "2.2.0"): [("yamlparse", "6.0", None)],
    ("wren", "web-router", "4.17.1"): [("json-schema", "0.4.0", "2.0.0")],
    ("wren", "web-router", "4.19.0"): [("json-schema", "1.0.0", "2.0.0")],
    ("crane", "tlscore", "3.0.13-1"): [("zlib-ng", "1:1.2.13.dfsg-1", None)],
}
STACKS = {  # deployment: [(ecosystem, package, version)]
    "pay-api-prod": [("heron", "httpkit", "2.28.1"), ("crane", "tlscore", "1.1.1w-1"),
                     ("plain", "authgate", "3.2.0"), ("heron", "yamlparse", "5.4")],
    "pay-api-stage": [("heron", "httpkit", "2.31.0"), ("crane", "tlscore", "3.0.11-1"),
                      ("plain", "authgate", "3.4.1")],
    "ledger-prod": [("heron", "dataframe", "1.5.3"), ("crane", "tlscore", "1.1.1n-0"),
                    ("plain", "logship", "1.9.0")],
    "wms-prod": [("wren", "web-router", "4.17.1"), ("crane", "zlib-ng", "1:1.2.11.dfsg-2"),
                 ("plain", "logship", "1.10.2")],
    "scanner-gw": [("crane", "tlscore", "1.1.1w-1"), ("crane", "zlib-ng", "1:1.2.13.dfsg-1")],
    "label-svc": [("wren", "json-schema", "0.4.0"), ("plain", "logship", "1.9.0")],
    "shop-web-prod": [("wren", "web-router", "4.17.1"), ("wren", "json-schema", "0.4.1"),
                      ("crane", "tlscore", "3.0.11-1")],
    "shop-web-stage": [("wren", "web-router", "4.18.2"), ("wren", "json-schema", "1.0.0")],
    "search-api": [("heron", "httpkit", "2.27.0"), ("heron", "yamlparse", "6.0"),
                   ("plain", "authgate", "3.2.0")],
    "etl-nightly": [("heron", "dataframe", "2.0.0"), ("heron", "yamlparse", "5.4"),
                    ("crane", "zlib-ng", "1:1.2.11.dfsg-2")],
    "bi-reports": [("heron", "dataframe", "2.1.4"), ("plain", "logship", "1.10.2")],
    "ml-scoring": [("heron", "dataframe", "1.5.3"), ("heron", "httpkit", "2.28.1"),
                   ("crane", "tlscore", "3.0.11-1")],
}
ADVISORIES = [  # id, ecosystem, package, ranges, severity, likelihood, day, exploited day
    ("EXP-2026-0114", "crane", "tlscore", [(None, "1.1.1w-1")], 92, 610, 12, 15),
    ("EXP-2026-0131", "heron", "httpkit", [(None, "2.31.0")], 74, 220, 18, None),
    ("EXP-2026-0137", "wren", "web-router", [("4.0.0", "4.18.2")], 81, 340, 20, 33),
    ("EXP-2026-0142", "heron", "yamlparse", [(None, "6.0")], 95, 480, 24, 26),
    ("EXP-2026-0150", "crane", "zlib-ng", [(None, "1:1.2.13.dfsg-1")], 63, 90, 26, None),
    ("EXP-2026-0156", "plain", "logship", [("1.0.0", "1.10.0")], 45, 40, 28, None),
    ("EXP-2026-0163", "crane", "tlscore", [("3.0.0", "3.0.13-1~deb1")], 88, 300, 31, None),
    ("EXP-2026-0171", "plain", "authgate", [(None, "3.4.1")], 97, 700, 33, 34),
    ("EXP-2026-0178", "wren", "json-schema", [(None, "0.4.1")], 38, 20, 35, None),
    ("EXP-2026-0182", "heron", "dataframe", [("1.0.0", "2.0.0")], 52, 60, 36, None),
]


class Client:
    def __init__(self, url):
        self.url = url.rstrip("/")
        self.n = 0

    def call(self, method, path, body=None, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if method == "POST" and not path.startswith("/_test/"):
            self.n += 1
            headers["Idempotency-Key"] = f"seed-{self.n}"
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            raise SystemExit(f"{method} {path} -> {e.code} {e.read().decode()[:200]}")


def pkg(eco, name, **rest):
    return dict({"ecosystem": eco, "package": name}, **rest)


def main(url):
    c = Client(url)
    c.call("POST", "/_test/reset", {
        "teams": [{"team_id": t, "token": tok} for t, tok in TEAMS],
        "deployments": [{"deployment_id": d, "team_id": t, "criticality": k, "windows": w}
                        for d, t, k, w in DEPLOYMENTS],
        "feed_token": "feed-demo", "scanner_token": "scan-demo", "ops_token": "ops-demo"})
    for (eco, name), versions in RELEASES.items():
        for v in versions:
            reqs = [{"package": r, "range": {"introduced": a, "fixed": b}}
                    for r, a, b in REQUIRES.get((eco, name, v), [])]
            c.call("POST", "/releases", pkg(eco, name, version=v, day=0, requires=reqs),
                   "feed-demo")
    for dep, stack in STACKS.items():
        c.call("POST", f"/deployments/{dep}/scans", {"day": 1, "packages": [
            pkg(e, n, version=v) for e, n, v in stack]}, "scan-demo")
    events = []
    for adv_id, eco, name, ranges, sev, like, day, exploited in ADVISORIES:
        events.append((day, 0, ("adv", adv_id, eco, name, ranges, sev, like)))
        if exploited is not None:
            events.append((exploited, 1, ("exploit", adv_id)))
    events.append((30, 2, ("yank", "crane", "tlscore", "3.0.13-1~deb1")))
    events.append((38, 2, ("freeze", "ledger-prod", 41, 43)))
    # stage 4: the vendor widens the tlscore 3.x advisory and raises its severity; the
    # dataframe advisory proves a false alarm; httpkit was exploited since day 35, reported
    # on day 39; the label-svc scan of day 36 (logship upgraded) arrives on day 39;
    # two teams accept a risk for a while
    events.append((37, 3, ("amend", "EXP-2026-0163", {"severity": 91, "ranges": [
        {"introduced": "3.0.0", "fixed": "3.0.13-1"}]})))
    events.append((38, 3, ("withdraw", "EXP-2026-0182")))
    events.append((39, 3, ("since", "EXP-2026-0131", 35)))
    events.append((39, 4, ("late", "label-svc", 36, [("wren", "json-schema", "0.4.0"),
                                                     ("plain", "logship", "1.10.2")])))
    events.append((39, 5, ("accept", "label-svc", "EXP-2026-0178", 60, "tok-wh")))
    events.append((40, 5, ("accept", "etl-nightly", "EXP-2026-0150", 48, "tok-data")))
    for day in range(2, 41):
        for _, _, ev in sorted(e for e in events if e[0] == day):
            if ev[0] == "adv":
                _, adv_id, eco, name, ranges, sev, like = ev
                c.call("POST", "/advisories", pkg(eco, name, advisory_id=adv_id, severity=sev,
                       likelihood=like, day=day, ranges=[{"introduced": a, "fixed": b}
                                                         for a, b in ranges]), "feed-demo")
            elif ev[0] == "exploit":
                c.call("POST", f"/advisories/{ev[1]}/exploited", {"day": day}, "feed-demo")
            elif ev[0] == "amend":
                c.call("POST", f"/advisories/{ev[1]}/amendments", dict(ev[2], day=day),
                       "feed-demo")
            elif ev[0] == "withdraw":
                c.call("POST", f"/advisories/{ev[1]}/withdrawal", {"day": day}, "feed-demo")
            elif ev[0] == "since":
                c.call("POST", f"/advisories/{ev[1]}/exploited", {"day": day, "since": ev[2]},
                       "feed-demo")
            elif ev[0] == "late":
                c.call("POST", f"/deployments/{ev[1]}/scans", {"day": ev[2], "packages": [
                    pkg(e, n, version=v) for e, n, v in ev[3]]}, "scan-demo")
            elif ev[0] == "accept":
                c.call("POST", "/acceptances", {"deployment_id": ev[1], "advisory_id": ev[2],
                                                "day": day, "until": ev[3]}, ev[4])
            elif ev[0] == "yank":
                c.call("POST", "/yanks", pkg(ev[1], ev[2], version=ev[3], day=day), "feed-demo")
            else:
                c.call("POST", "/freezes", {"deployment_id": ev[1], "from": ev[2],
                                            "until": ev[3], "day": day}, "ops-demo")
        if day >= 34:   # operations asks for a small daily plan near the end
            c.call("POST", "/plans", {"day": day, "slots": 2}, "ops-demo")
    print(f"Seeded {url}: {len(DEPLOYMENTS)} deployments, {len(ADVISORIES)} advisories, day 40"
          " (one amended, one withdrawn, a late scan, two accepted risks).")
    print(f"Open {url.rstrip('/')}/dashboard and enter the ops token: ops-demo")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080")
