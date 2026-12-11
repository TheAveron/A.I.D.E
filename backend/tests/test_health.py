"""The health check of the uptime monitor."""

import pytest
from test_hardening import env  # noqa: F401  (pytest fixture)

from app.api import health
from app.database import get_db


@pytest.fixture
def henv(env):  # noqa: F811
    env.client.app.include_router(health.router)
    return env


def test_health_ok_when_the_database_answers(henv):
    r = henv.client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_health_503_when_the_database_is_down(henv):
    class DownSession:
        def execute(self, *args, **kwargs):
            from sqlalchemy.exc import OperationalError

            raise OperationalError("SELECT 1", {}, Exception("down"))

    henv.client.app.dependency_overrides[get_db] = lambda: DownSession()
    r = henv.client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"detail": "Database unavailable"}
    # A monitor asking with HEAD gets the same answer, without a body
    r = henv.client.head("/health")
    assert r.status_code == 503


def test_health_answers_head_too(henv):
    r = henv.client.head("/health")
    assert r.status_code == 200
    assert r.content == b""
