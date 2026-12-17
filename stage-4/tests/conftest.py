"""pytest setup for stage-4/tests.

test_api.py talks to a running service over HTTP and needs only httpx and pytest.
test_internal.py, test_versions.py, test_rule4.py and test_timeline.py import the
service's own modules (app/, which needs numpy and python-sat) and call them in-process. Where those cannot be imported,
pytest leaves them out and says so in the report header; run them inside the
image instead (RUN.md).
"""
import os
import sys

_STAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_IN_IMAGE_CMD = ('docker run --rm -v "$PWD/stage-4/tests:/srv/tests" exposure-s4 '
                 "python -m unittest tests.test_internal tests.test_versions tests.test_rule4 "
                 "tests.test_timeline")
_IN_PROCESS = ["test_internal.py", "test_versions.py", "test_rule4.py", "test_timeline.py"]

if _STAGE not in sys.path:
    sys.path.insert(0, _STAGE)

try:
    import app.service  # noqa: F401  (pulls in numpy and python-sat through the planner)
    _INTERNAL_REASON = None
except ImportError as exc:
    _INTERNAL_REASON = f"cannot import app ({exc})"

collect_ignore = [] if _INTERNAL_REASON is None else list(_IN_PROCESS)


def pytest_report_header(config):
    if _INTERNAL_REASON is None:
        return None
    return (f"tests/{', tests/'.join(_IN_PROCESS)} not collected: {_INTERNAL_REASON}. "
            f"Run them inside the image: {_IN_IMAGE_CMD}")
