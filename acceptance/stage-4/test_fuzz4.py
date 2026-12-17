"""§4 "Every error is answered with ... 4xx"; no 5xx (any 5xx is a failure of the service): random malformed bodies,
paths and parameters on the stage-4 requests and parameters."""
import json
import random

from lib import FEED, OPS, SCAN, T1, new_key, ok
from lib4 import R

JUNK = [None, True, False, 0, -1, 1.5, 2 ** 53, 2 ** 64, -(2 ** 63), "", "x", "1", "0", [], [1], {}, {"a": 1}, "é",
        "\u0000", "9" * 400, 1e308, 3.0]


def _rnd_val(rnd):
    return rnd.choice(JUNK + [rnd.randint(-5, 400)])


def _mutate(rnd, base):
    b = dict(base)
    for _ in range(rnd.randint(1, 3)):
        op = rnd.random()
        k = rnd.choice(sorted(b) + ["extra", "day", "since", "until", "ranges", "severity"])
        if op < 0.4:
            b[k] = _rnd_val(rnd)
        elif op < 0.6:
            b.pop(k, None)
        elif op < 0.8 and k == "ranges":
            b[k] = [rnd.choice([R(None, None), R("x", None), {"introduced": 1}, [], None, R("2.0.0", "1.0.0")])]
        else:
            b[k] = rnd.choice([[_rnd_val(rnd)], {"x": _rnd_val(rnd)}])
    return b


def test_no_5xx_on_stage4_requests(api):
    ok(api.release("libz", "1.0.0", 0))
    ok(api.release("libz", "1.2.0", 0))
    ok(api.advisory("A1", "libz", [R(None, "1.2.0")], 60, 0))
    ok(api.scan("d1", {"libz": "1.0.0"}, 1))
    rnd = random.Random(94)
    shapes = [("/advisories/%s/amendments", FEED, {"day": 30, "severity": 40, "ranges": [R(None, "1.2.0")]}),
              ("/advisories/%s/withdrawal", FEED, {"day": 30}),
              ("/advisories/%s/exploited", FEED, {"day": 30, "since": 2}),
              ("/acceptances", OPS, {"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 30}),
              ("/deployments/d1/scans", SCAN, {"day": 20, "packages": [{"package": "libz", "version": "1.0.0"}]})]
    bad = []
    for i in range(400):
        path, tok, base = rnd.choice(shapes)
        if "%s" in path:
            path = path % rnd.choice(["A1", "NOPE", "", "%00", "a" * 300, "A1%2F..", "1"])
        tok = rnd.choice([tok, tok, T1, "nope", None])
        body = _mutate(rnd, base) if rnd.random() < 0.9 else rnd.choice([[], "x", 3, None])
        raw = json.dumps(body).encode() if rnd.random() < 0.95 else b'{"day": 3,'
        r = api.call("POST", path, tok, raw=raw, key=rnd.choice([new_key(), new_key(), None, "k" * 300]))
        if r.status_code >= 500:
            bad.append((path, body, r.status_code))
    for i in range(200):
        params = {k: _rnd_val(rnd) for k in rnd.sample(["as_of", "known", "limit", "after", "ecosystem",
                                                         "deployment_id"], rnd.randint(1, 4))}
        params = {k: (json.dumps(v) if not isinstance(v, str) else v) for k, v in params.items()}
        path = rnd.choice(["/exposures", "/summary", "/deployments/d1", "/advisories/A1"])
        r = api.get(path, rnd.choice([OPS, T1]), params=params)
        if r.status_code >= 500:
            bad.append((path, params, r.status_code))
    assert not bad, bad[:5]
