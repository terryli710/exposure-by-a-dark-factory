"""In-process checks of stage 4's exposures over time, on random request sequences:

- the runs the state keeps step by step equal the runs worked out from scratch
  (timeline.runs_of), and `open` holds exactly the runs that hold now;
- a read with `known` equals the same read on a service that was sent only the
  requests accepted before the first one with a day greater than `known` (the
  sentence of "Reading what was known", taken literally);
- the numpy reads equal the plain-Python reads (used for days beyond int64).

Run inside the image: docker run --rm -v "$PWD/stage-4/tests:/srv/tests" exposure-s4
python -m unittest tests.test_timeline  (from the repository root)
"""
import json
import random
import tempfile
import unittest

from app import api, reads, service, timeline

DEPS = ["d1", "d2", "d3", "d4"]
RESET = {"teams": [{"team_id": "t1", "token": "tok-t1"}],
         "deployments": [{"deployment_id": d, "team_id": "t1", "criticality": 1 + i,
                          "windows": [0]} for i, d in enumerate(DEPS)],
         "feed_token": "tok-feed", "scanner_token": "tok-scan", "ops_token": "tok-ops"}
VERSIONS = [f"1.{i}.0" for i in range(6)]
PACKAGES = ["libz", "zed"]


def call(svc, method, path, body=None, tok="tok-ops", key="k"):
    headers = [("Authorization", f"Bearer {tok}"), ("Idempotency-Key", key)]
    raw = b"" if body is None else json.dumps(body).encode()
    status, payload, text = api.handle(svc, method, path, headers, raw)
    return status, payload if payload is not None else (json.loads(text) if text else None)


def fresh():
    d = tempfile.TemporaryDirectory()
    svc = service.Service(d.name)
    svc.reset(RESET)
    return d, svc


class Quarter:
    """A random quarter; `sent` keeps every accepted request in order."""

    def __init__(self, seed, steps):
        self.rng = random.Random(seed)
        self.dir, self.svc = fresh()
        self.sent = []
        self.n = 0
        self.advs = []
        for p in PACKAGES:
            for v in VERSIONS:
                self.send("POST", "/releases", {"package": p, "version": v, "day": 0}, "tok-feed")
        for _ in range(steps):
            self.step()

    def send(self, method, path, body, tok):
        self.n += 1
        status, resp = call(self.svc, method, path, body, tok, key=f"q{self.n}")
        if status in (200, 201):
            self.sent.append((method, path, body, tok))
        return status, resp

    def ranges(self):
        a = self.rng.randrange(-1, 5)
        b = self.rng.randrange(a + 1, 7)
        return [{"introduced": None if a < 0 else VERSIONS[a],
                 "fixed": None if b >= 6 else VERSIONS[b]}]

    def step(self):
        rng, top = self.rng, self.svc.state.max_day
        kind = rng.choices(["scan", "late", "adv", "amend", "withdraw", "flag", "accept",
                            "change"], [30, 20, 6, 8, 1, 3, 6, 3])[0]
        day = top + rng.choice([0, 0, 0, 1, 2])
        dep = rng.choice(DEPS)
        if kind in ("scan", "late"):
            if kind == "late":
                day = max(0, top - rng.randrange(0, 17))
            pkgs = [{"package": p, "version": rng.choice(VERSIONS)}
                    for p in PACKAGES if rng.random() < 0.8]
            self.send("POST", f"/deployments/{dep}/scans", {"day": day, "packages": pkgs},
                      "tok-scan")
        elif kind == "adv" or not self.advs:
            adv_id = f"A{len(self.advs)}"
            if self.send("POST", "/advisories", {
                    "advisory_id": adv_id, "package": rng.choice(PACKAGES),
                    "ranges": self.ranges(), "severity": rng.randrange(0, 101),
                    "likelihood": 1, "day": day}, "tok-feed")[0] == 201:
                self.advs.append(adv_id)
        elif kind == "amend":
            body = {"day": day}
            if rng.random() < 0.7:
                body["ranges"] = self.ranges()
            if rng.random() < 0.5 or "ranges" not in body:
                body["severity"] = rng.randrange(0, 101)
            self.send("POST", f"/advisories/{rng.choice(self.advs)}/amendments", body, "tok-feed")
        elif kind == "withdraw":
            self.send("POST", f"/advisories/{rng.choice(self.advs)}/withdrawal", {"day": day},
                      "tok-feed")
        elif kind == "flag":
            self.send("POST", f"/advisories/{rng.choice(self.advs)}/exploited",
                      {"day": day, "since": rng.randrange(0, day + 1)}, "tok-feed")
        elif kind == "accept":
            self.send("POST", "/acceptances", {
                "deployment_id": dep, "advisory_id": rng.choice(self.advs),
                "until": day + rng.randrange(0, 12), "day": day}, "tok-ops")
        else:
            self.send("POST", f"/deployments/{dep}/changes",
                      {"day": day, "criticality": rng.randrange(1, 6)}, "tok-ops")


def reads_of(svc, x, known=None):
    q = f"as_of={x}" + ("" if known is None else f"&known={known}")
    ex = call(svc, "GET", f"/exposures?limit=500&{q}")
    sm = call(svc, "GET", f"/summary?{q}")
    assert ex[0] == 200 and sm[0] == 200, (ex, sm)
    return ex[1], sm[1]


class TimelineTests(unittest.TestCase):
    def test_runs_kept_step_by_step_equal_runs_from_scratch(self):
        for seed in range(12):
            q = Quarter(seed, 250)
            st = q.svc.state
            for dep in st.deployments.values():
                want = sorted(timeline.runs_of(dep.scans, st.adv_by_pkg, st.advisories),
                              key=repr)
                self.assertEqual(sorted(dep.runs, key=repr), want, (seed, dep.id))
                now = {}
                for r in want:
                    if r[timeline.END_DAY] is None:
                        now.setdefault(r[1], {})[r[0]] = r[2]
                self.assertEqual(st.open[dep.id], now)
            # the log rebuilds the same runs
            again = service.rebuild(q.svc.log.lines)
            for dep_id, dep in st.deployments.items():
                self.assertEqual(sorted(again.deployments[dep_id].runs, key=repr),
                                 sorted(dep.runs, key=repr))
            q.dir.cleanup()

    def test_known_equals_a_service_sent_only_the_earlier_requests(self):
        checked = 0
        for seed in range(6):
            q = Quarter(100 + seed, 220)
            st = q.svc.state
            rng = random.Random(seed)
            for _ in range(10):
                known = rng.randrange(0, st.max_day + 1)
                x = rng.randrange(max(0, known - 16), known + 1)
                cut = st.cut_of(known)
                # the accepted requests before the cut (seq counts every applied request,
                # so find the cut by day: the first accepted request with a day > known)
                prefix = []
                for req in q.sent:
                    if req[2]["day"] > known:
                        break
                    prefix.append(req)
                d, other = fresh()
                for i, (method, path, body, tok) in enumerate(prefix):
                    self.assertIn(call(other, method, path, body, tok, key=f"p{i}")[0], (200, 201))
                if other.state.max_day < x:
                    d.cleanup()
                    continue
                got = reads_of(q.svc, x, known)
                want = reads_of(other, x)
                self.assertEqual(got, want, (seed, x, known, cut))
                checked += 1
                d.cleanup()
            q.dir.cleanup()
        self.assertGreater(checked, 20)

    def test_numpy_reads_equal_python_reads(self):
        for seed in range(4):
            q = Quarter(200 + seed, 200)
            st = q.svc.state
            cases = [(x, k) for x in range(0, st.max_day + 1, 3)
                     for k in (None, x, min(st.max_day, x + 5))]
            fast = [reads_of(q.svc, x, k) for x, k in cases]
            small = reads._small
            reads._small = lambda st: False
            try:
                st.views.clear()
                st.past.clear()
                st.summary_cache = None
                slow = [reads_of(q.svc, x, k) for x, k in cases]
            finally:
                reads._small = small
            self.assertEqual(fast, slow, seed)
            q.dir.cleanup()


if __name__ == "__main__":
    unittest.main()
