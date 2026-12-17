"""Make stage3-export.json and stage3-responses.json from a running stage-3 service
(the accepted stage-3/ folder, c609a23). Usage: python make_stage3_fixture.py URL

Plays a short quarter over three ecosystems (the reset of test_api.py), keeps every
response with the key and body that produced it, then saves the service's export."""
import json
import os
import sys

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from test_api import RESET  # noqa: E402

F, S, O = "tok-feed", "tok-scan", "tok-ops"
STEPS = [
    ("/releases", {"package": "libz", "version": "1.0.0", "day": 0}, F),
    ("/releases", {"package": "libz", "version": "1.1.0", "day": 0}, F),
    ("/releases", {"package": "libz", "version": "2.0.0", "day": 0}, F),
    ("/releases", {"ecosystem": "heron", "package": "web", "version": "1.0", "day": 0}, F),
    ("/releases", {"ecosystem": "heron", "package": "web", "version": "1.2", "day": 0}, F),
    ("/releases", {"ecosystem": "crane", "package": "log", "version": "1.0.0", "day": 1}, F),
    ("/releases", {"ecosystem": "crane", "package": "log", "version": "1.4.0", "day": 1}, F),
    ("/releases", {"package": "libz", "version": "2.0.0", "day": 1}, F),             # 409
    ("/releases", {"package": "app", "version": "1.0.0", "day": 1, "requires": [
        {"package": "libz", "range": {"introduced": "1.0.0", "fixed": "3.0.0"}}]}, F),
    ("/deployments/d1/scans", {"day": 1, "packages": [
        {"package": "libz", "version": "1.0.0"}, {"package": "app", "version": "1.0.0"},
        {"ecosystem": "heron", "package": "web", "version": "1.0"},
        {"ecosystem": "crane", "package": "log", "version": "1.0.0"}]}, S),
    ("/deployments/d2/scans", {"day": 1, "packages": [
        {"package": "libz", "version": "1.1.0"},
        {"ecosystem": "heron", "package": "web", "version": "1.0"}]}, S),
    ("/advisories", {"advisory_id": "A1", "package": "libz", "severity": 80, "likelihood": 5,
                     "day": 2, "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, F),
    ("/advisories", {"advisory_id": "A2", "ecosystem": "heron", "package": "web",
                     "severity": 40, "likelihood": 9, "day": 2,
                     "ranges": [{"introduced": "1.0", "fixed": "1.2"}]}, F),
    ("/advisories", {"advisory_id": "A3", "ecosystem": "crane", "package": "log",
                     "severity": 95, "likelihood": 2, "day": 3,
                     "ranges": [{"introduced": None, "fixed": "1.4.0"}]}, F),
    ("/advisories/A1/exploited", {"day": 3}, F),
    ("/deployments/d1/changes", {"day": 3, "criticality": 4}, O),
    ("/yanks", {"package": "libz", "version": "1.1.0", "day": 4}, F),
    ("/freezes", {"deployment_id": "d2", "from": 7, "until": 9, "day": 4}, O),
    ("/plans", {"day": 7, "slots": 2}, O),
    ("/deployments/d1/scans", {"day": 8, "packages": [
        {"package": "libz", "version": "2.0.0"},
        {"ecosystem": "heron", "package": "web", "version": "1.0"},
        {"ecosystem": "crane", "package": "log", "version": "1.0.0"}]}, S),
    ("/plans", {"day": 10, "slots": 3}, O),
    ("/releases", {"package": "libq", "version": "1.0.0", "day": 1}, F),             # stale
    ("/deployments/d2/scans", {"day": 6, "packages": [                                # stale
        {"package": "libz", "version": "2.0.0"}]}, S),
    ("/advisories/A2/exploited", {"day": 10}, F),
    ("/tokens", {"team_id": "t2", "token": "tok-t2b", "day": 10}, O),
]


def main(url):
    out = []
    with httpx.Client(base_url=url, timeout=10) as c:
        assert c.post("/_test/reset", json=RESET).status_code == 204
        for i, (path, body, tok) in enumerate(STEPS):
            key = f"s3-{i}"
            r = c.post(path, json=body, headers={"Authorization": f"Bearer {tok}",
                                                  "Idempotency-Key": key})
            out.append({"path": path, "body": body, "token": tok, "key": key,
                        "status": r.status_code, "response": r.json()})
        reads = {}
        for path in ("/exposures", "/summary", "/deployments/d1", "/deployments/d2"):
            reads[path] = c.get(path, headers={"Authorization": f"Bearer {O}"}).json()
            for day in (3, 7):
                reads[f"{path}?as_of={day}"] = c.get(
                    path, params={"as_of": day}, headers={"Authorization": f"Bearer {O}"}).json()
        doc = c.get("/_test/export").json()
    with open(os.path.join(HERE, "stage3-export.json"), "w") as f:
        json.dump(doc, f)
    with open(os.path.join(HERE, "stage3-responses.json"), "w") as f:
        json.dump({"posts": out, "reads": reads}, f, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
