"""POST /auth/logout-all signs the account out of every session."""

from test_hardening import env  # noqa: F401  (pytest fixture)
from test_token_revocation import _bearer, _me, _token  # noqa: F401


def test_logout_all_revokes_every_token_of_the_account(env):  # noqa: F811
    first = _token(env)
    second = _token(env)
    assert _me(env, first) == 200

    r = env.client.post("/auth/logout-all", headers=_bearer(first))
    assert r.status_code == 204

    assert _me(env, first) == 401  # this session too
    assert _me(env, second) == 401


def test_logging_in_again_works_after_logout_all(env):  # noqa: F811
    env.client.post("/auth/logout-all", headers=env.h("alice"))
    r = env.client.post("/auth/login", json={"username": "alice", "password": "pw"})
    assert r.status_code == 202
    assert _me(env, r.json()["access_token"]) == 200


def test_logout_all_leaves_other_accounts_alone(env):  # noqa: F811
    other = _token(env, "newbie")
    env.client.post("/auth/logout-all", headers=env.h("alice"))
    assert _me(env, other) == 200


def test_logout_all_needs_a_valid_token(env):  # noqa: F811
    r = env.client.post("/auth/logout-all")
    assert r.status_code in (401, 403)
