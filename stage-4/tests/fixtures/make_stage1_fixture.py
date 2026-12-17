"""Make stage1-export.json and stage1-responses.json from a running stage-1 service
(the accepted stage-1/ folder). Usage: python make_stage1_fixture.py http://localhost:8080

Plays a short quarter (the reset of test_api.py), keeps every response with the
key and body that produced it, then saves the service's export."""
import json
import os
import sys

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from test_api import RESET  # noqa: E402

STEPS = [
    ("/releases", {"package": "libz", "version": "1.0.0", "day": 0}, "tok-feed"),
    ("/releases", {"package": "libz", "version": "2.0.0", "day": 0}, "tok-feed"),
    ("/releases", {"package": "libz", "version": "2.0.0", "day": 0}, "tok-feed"),   # 409
    ("/deployments/d1/scans", {"day": 1, "packages": [{"package": "libz", "version": "1.0.0"}]},
     "tok-scan"),
    ("/deployments/d2/scans", {"day": 1, "packages": [{"package": "libz", "version": "9.9.9"}]},
     "tok-scan"),                                                                     # 409
    ("/advisories", {"advisory_id": "A1", "package": "libz", "severity": 80, "likelihood": 5,
                     "day": 2, "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "tok-feed"),
    ("/advisories/A1/exploited", {"day": 3}, "tok-feed"),
    ("/deployments/d1/changes", {"day": 3, "criticality": 4}, "tok-ops"),
    ("/plans", {"day": 7, "slots": 2}, "tok-ops"),
    ("/releases", {"package": "libq", "version": "1.0.0", "day": 1}, "tok-feed"),    # stale
    ("/tokens", {"team_id": "t2", "token": "tok-t2b", "day": 7}, "tok-ops"),
]


def main(url):
    out = []
    with httpx.Client(base_url=url, timeout=10) as c:
        assert c.post("/_test/reset", json=RESET).status_code == 204
        for i, (path, body, tok) in enumerate(STEPS):
            key = f"s1-{i}"
            r = c.post(path, json=body, headers={"Authorization": f"Bearer {tok}",
                                                  "Idempotency-Key": key})
            out.append({"path": path, "body": body, "token": tok, "key": key,
                        "status": r.status_code, "response": r.json()})
        doc = c.get("/_test/export").json()
    with open(os.path.join(HERE, "stage1-export.json"), "w") as f:
        json.dump(doc, f)
    with open(os.path.join(HERE, "stage1-responses.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
