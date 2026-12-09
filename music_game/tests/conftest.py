import os, sys
import fakeredis
import pytest

# make the app/worker modules importable the same way they are inside the containers
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "worker"), os.path.join(ROOT, "api")]
for name in ["RABBIT_HOST", "RABBIT_USER", "RABBIT_PASS", "REDIS_HOST"]:
    os.environ.setdefault(name, "localhost")


@pytest.fixture
def r():
    return fakeredis.FakeRedis(decode_responses=True)
