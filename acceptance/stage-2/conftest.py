import pytest

from lib import Api, world


@pytest.fixture
def api():
    a = Api()
    a.reset(world())
    yield a
    a.close()


@pytest.fixture
def raw_api():
    a = Api()
    yield a
    a.close()
