"""In-process tests of fault handling (N2). Run inside the image, which has numpy:
docker run --rm -v "$PWD/stage-3/tests:/srv/tests" exposure-s3 python -m unittest tests.test_internal  (from the repository root)
"""
import json
import tempfile
import unittest

from app import api, service

RESET = {"teams": [{"team_id": "t1", "token": "tok-t1"}],
         "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 2,
                          "windows": [0]}],
         "feed_token": "tok-feed", "scanner_token": "tok-scan", "ops_token": "tok-ops"}


def call(svc, method, path, body=None, tok="tok-feed", key="k1"):
    headers = [("Authorization", f"Bearer {tok}"), ("Idempotency-Key", key)]
    raw = b"" if body is None else json.dumps(body).encode()
    status, payload, text = api.handle(svc, method, path, headers, raw)
    return status, payload if payload is not None else (json.loads(text) if text else None)


class FaultTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.svc = service.Service(self.dir.name)
        self.svc.reset(RESET)

    def tearDown(self):
        self.dir.cleanup()

    def test_internal_fault_is_500_and_state_is_restored(self):
        ok = {"package": "libz", "version": "1.0.0", "day": 3}
        self.assertEqual(call(self.svc, "POST", "/releases", ok, key="a")[0], 201)
        parser, apply = service.OPS["release"]

        def broken(st, caller, pid, args, rec):
            result = apply(st, caller, pid, args, rec)
            if args["version"] == (1, 1, 0):  # half-applied change in memory, then a fault
                raise RuntimeError("bug")
            return result
        service.OPS["release"] = (parser, broken)
        try:
            status, body = call(self.svc, "POST", "/releases",
                                {"package": "libz", "version": "1.1.0", "day": 5}, key="b")
        finally:
            service.OPS["release"] = (parser, apply)
        self.assertEqual(status, 500)
        self.assertEqual(body["error"]["code"], "internal_error")
        # memory was rebuilt from the log: the faulty release and its day are gone
        self.assertNotIn((1, 1, 0), self.svc.state.releases[("plain", "libz")])
        self.assertEqual(self.svc.state.max_day, 3)
        # the key was not remembered; the same request now succeeds
        status, _ = call(self.svc, "POST", "/releases",
                         {"package": "libz", "version": "1.1.0", "day": 5}, key="b")
        self.assertEqual(status, 201)

    def test_reset_lets_the_old_state_go(self):
        # regression (tester's memory note on 4be71fa): after a reset nothing keeps the old
        # state, its late-scan snapshots or its views alive
        import gc
        import weakref
        for k, d in enumerate((3, 5, 7)):
            call(self.svc, "POST", "/releases", {"package": "libz", "version": f"1.{k}.0", "day": d},
                 key=f"r{k}")
        call(self.svc, "GET", "/summary", tok="tok-ops")
        old = weakref.ref(self.svc.state)
        self.svc.reset(RESET)
        gc.collect()
        self.assertIsNone(old())

    def test_fault_in_a_read_is_500(self):
        from app import reads
        original = reads.summary
        reads.summary = lambda *a: 1 / 0
        try:
            status, body = call(self.svc, "GET", "/summary", tok="tok-ops")
        finally:
            reads.summary = original
        self.assertEqual(status, 500)
        self.assertEqual(body["error"]["code"], "internal_error")

    def test_bad_input_is_still_422(self):
        for raw in [b"[1,2]", b'{"package": 5}', b"\xff\xfe", b"[" * 100000, b"1" * 5000]:
            status, payload, _ = api.handle(self.svc, "POST", "/releases",
                                            [("Authorization", "Bearer tok-feed"),
                                             ("Idempotency-Key", "z")], raw)
            self.assertEqual(status, 422, raw[:20])
            self.assertEqual(payload["error"]["code"], "validation_failed")
        status, _, _ = api.handle(self.svc, "GET", "/exposures?limit=%ff",
                                  [("Authorization", "Bearer tok-ops")], b"")
        self.assertEqual(status, 422)


if __name__ == "__main__":
    unittest.main()
