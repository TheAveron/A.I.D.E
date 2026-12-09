"""Linking an account to Discord and logging in with it (Discord itself is
replaced by a stand-in: discord_oauth.identify)."""

from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import admin, discord_auth, global_roles, notifications
from app.core import discord_oauth, settings
from app.core.discord_oauth import DiscordError, DiscordUser
from app.database import DiscordAccount, DiscordAuthCode, Notification, User
from app.database.clock import utcnow

SITE = "https://aide.example"
ALICE_DISCORD = DiscordUser(discord_id="200000000000000001", username="Alice#RP")
OTHER_DISCORD = DiscordUser(discord_id="200000000000000002", username="Autre")


@pytest.fixture
def denv(env, monkeypatch):  # noqa: F811
    """env + Discord login, set up and served over HTTPS; "root" is an admin.
    Discord answers with ALICE_DISCORD for the code "alice", OTHER_DISCORD
    for "other", and fails for anything else."""
    app = env.client.app
    for module in (discord_auth, admin, global_roles, notifications):
        app.include_router(module.router)
    monkeypatch.setattr(settings, "DISCORD_CLIENT_ID", "123")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_SECRET", "secret")
    monkeypatch.setattr(settings, "SITE_URL", SITE)
    # No server id: no account creation with Discord (test_discord_signup)
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "")
    asked = []

    def identify(code):
        asked.append(code)
        if code == "alice":
            return ALICE_DISCORD
        if code == "other":
            return OTHER_DISCORD
        raise DiscordError("HTTPError")

    monkeypatch.setattr(discord_oauth, "identify", identify)
    discord_auth.callback_limiter.clear()
    discord_auth.exchange_limiter.clear()
    s = env.Session()
    s.add(User(user_id=40, username="root", hashed_password=PW_HASH, is_admin=True))
    s.commit()
    s.close()
    # The cookie is Secure: the browser of the tests is on https too
    env.web = TestClient(app, base_url="https://testserver", follow_redirects=False)
    env.asked = asked
    return env


def _start_link(env, who="alice", password="pw"):
    return env.web.post(
        "/auth/discord/link", json={"password": password}, headers=env.h(who)
    )


def _state(url):
    query = parse_qs(urlparse(url).query)
    return query["state"][0]


def _back(env, code, state, **params):
    return env.web.get(
        "/auth/discord/callback", params={"code": code, "state": state, **params}
    )


def _link(env, code="alice", who="alice"):
    r = _start_link(env, who)
    assert r.status_code == 200, r.text
    return _back(env, code, _state(r.json()["url"]))


def _login(env, code="alice"):
    r = env.web.get("/auth/discord/login")
    assert r.status_code == 303, r.text
    return _back(env, code, _state(r.headers["location"]))


def _linked(env):
    s = env.Session()
    try:
        return {(a.user_id, a.discord_id) for a in s.query(DiscordAccount)}
    finally:
        s.close()


# Off unless set up, and over HTTPS


def test_nothing_works_without_https_or_settings(denv, monkeypatch):
    assert denv.web.get("/auth/discord/enabled").json()["enabled"] is True
    monkeypatch.setattr(settings, "SITE_URL", "http://aide.example")
    assert denv.web.get("/auth/discord/enabled").json()["enabled"] is False
    assert denv.web.get("/auth/discord/login").status_code == 404
    assert _start_link(denv).status_code == 404
    # Development, on the machine itself
    monkeypatch.setattr(settings, "SITE_URL", "http://localhost:5173")
    assert denv.web.get("/auth/discord/enabled").json()["enabled"] is True
    monkeypatch.setattr(settings, "SITE_URL", "http://localhost.evil.example")
    assert denv.web.get("/auth/discord/enabled").json()["enabled"] is False
    monkeypatch.setattr(settings, "SITE_URL", SITE)
    monkeypatch.setattr(settings, "DISCORD_CLIENT_SECRET", "")
    assert denv.web.get("/auth/discord/login").status_code == 404


def test_the_address_of_discord(denv):
    r = denv.web.get("/auth/discord/login")
    url = urlparse(r.headers["location"])
    assert (url.scheme, url.netloc) == ("https", "discord.com")
    query = parse_qs(url.query)
    # Nothing more (denv has no server id: no account creation, so no
    # membership scope either)
    assert query["scope"] == ["identify"]
    assert query["redirect_uri"] == [SITE + "/auth/discord/callback"]
    assert query["client_id"] == ["123"]
    assert len(query["state"][0]) >= 40
    cookie = r.headers["set-cookie"]
    for part in ("HttpOnly", "Secure", "SameSite=lax", "Path=/auth/discord"):
        assert part.lower() in cookie.lower(), part
    assert "secret" not in r.headers["location"]


# Linking


def test_linking_asks_for_the_password(denv):
    assert (
        denv.web.post("/auth/discord/link", json={"password": "pw"}).status_code == 401
    )
    r = _start_link(denv, password="wrong")
    assert r.status_code == 403
    assert _linked(denv) == set()


def test_linking_an_account(denv):
    r = _link(denv)
    assert r.status_code == 303
    assert r.headers["location"] == "/parametres?discord=lie"
    assert _linked(denv) == {(1, ALICE_DISCORD.discord_id)}
    r = denv.web.get("/auth/discord/status", headers=denv.h("alice"))
    assert r.json()["linked"] is True
    assert r.json()["discord_username"] == "Alice#RP"
    # The owner is told, in case it was not them
    s = denv.Session()
    (note,) = s.query(Notification).filter(Notification.user_id == 1).all()
    assert "Alice#RP" in note.message
    s.close()
    # Once is enough
    assert _start_link(denv).status_code == 409


def test_a_discord_account_opens_one_site_account(denv):
    assert _link(denv).status_code == 303
    r = _link(denv, code="alice", who="newbie")
    assert r.headers["location"] == "/parametres?discord=deja-lie"
    assert _linked(denv) == {(1, ALICE_DISCORD.discord_id)}


def test_a_forged_or_replayed_return_is_refused(denv):
    r = _start_link(denv)
    state = _state(r.json()["url"])
    # Another state than the cookie's (a link forged by another site)
    r = _back(denv, "alice", "x" * 43)
    assert r.headers["location"] == "/login?discord=expire"
    # No cookie at all
    other = TestClient(
        denv.client.app, base_url="https://testserver", follow_redirects=False
    )
    r = other.get("/auth/discord/callback", params={"code": "alice", "state": state})
    assert r.headers["location"] == "/login?discord=expire"
    assert denv.asked == []  # Discord was not even asked
    # A wrong return throws the cookie away: start again. The real return
    # works once (the cookie is deleted on the way back)
    state = _state(_start_link(denv).json()["url"])
    assert _back(denv, "alice", state).headers["location"] == "/parametres?discord=lie"
    assert _back(denv, "alice", state).headers["location"] == "/login?discord=expire"


def test_a_cookie_that_is_not_ours_is_refused(denv):
    # An access token of the site is signed with the same key: not a state
    token = denv.h("alice")["Authorization"].split()[1]
    denv.web.cookies.set(
        "aide_discord_oauth", token, domain="testserver", path="/auth/discord"
    )
    r = _back(denv, "alice", "anything")
    assert r.headers["location"] == "/login?discord=expire"


def test_cancelling_or_a_failing_discord(denv):
    r = _start_link(denv)
    state = _state(r.json()["url"])
    r = denv.web.get(
        "/auth/discord/callback", params={"error": "access_denied", "state": state}
    )
    assert r.headers["location"] == "/parametres?discord=refuse"
    assert (
        _link(denv, code="broken").headers["location"] == "/parametres?discord=erreur"
    )
    assert _linked(denv) == set()


def test_unlinking_asks_for_the_password(denv):
    assert _link(denv).status_code == 303
    r = denv.web.post(
        "/auth/discord/unlink", json={"password": "wrong"}, headers=denv.h("alice")
    )
    assert r.status_code == 403
    r = denv.web.post(
        "/auth/discord/unlink", json={"password": "pw"}, headers=denv.h("alice")
    )
    assert r.status_code == 204
    assert _linked(denv) == set()
    r = denv.web.post(
        "/auth/discord/unlink", json={"password": "pw"}, headers=denv.h("alice")
    )
    assert r.status_code == 404


def test_an_admin_can_unlink_a_lost_discord_account(denv):
    assert _link(denv).status_code == 303
    r = denv.web.get("/admin/users", params={"q": "alice"}, headers=denv.h("root"))
    assert r.json()[0]["discord_username"] == "Alice#RP"
    r = denv.web.delete("/admin/users/1/discord", headers=denv.h("alice"))
    assert r.status_code == 403
    r = denv.web.delete("/admin/users/1/discord", headers=denv.h("root"))
    assert r.status_code == 204
    assert _linked(denv) == set()
    r = denv.web.get("/admin/audit", headers=denv.h("root"))
    assert r.json()[0]["action"] == "discord_unlinked"
    assert r.json()[0]["detail"] == "Alice#RP"


# Logging in


def test_logging_in_with_a_linked_account(denv):
    assert _link(denv).status_code == 303
    r = _login(denv)
    location = r.headers["location"]
    assert location.startswith("/connexion/discord#code=")
    # In the fragment: never in a query string a server could log
    assert "?" not in location
    code = location.split("#code=")[1]
    r = denv.web.post("/auth/discord/exchange", json={"code": code})
    assert r.status_code == 202, r.text
    token = r.json()["access_token"]
    me = denv.web.get(
        "/auth/discord/status", headers={"Authorization": f"Bearer {token}"}
    )
    assert me.status_code == 200 and me.json()["linked"] is True
    # Once only
    r = denv.web.post("/auth/discord/exchange", json={"code": code})
    assert r.status_code == 401


def test_the_one_time_code_lasts_a_minute(denv):
    assert _link(denv).status_code == 303
    code = _login(denv).headers["location"].split("#code=")[1]
    s = denv.Session()
    row = s.query(DiscordAuthCode).one()
    assert row.code_hash != code  # only its hash is kept
    row.expires_at = utcnow()
    s.commit()
    s.close()
    r = denv.web.post("/auth/discord/exchange", json={"code": code})
    assert r.status_code == 401


def test_an_unknown_discord_account_does_not_log_in(denv):
    assert _link(denv).status_code == 303
    r = _login(denv, code="other")
    assert r.headers["location"] == "/login?discord=inconnu"


def test_the_staff_logs_in_with_a_password_only(denv):
    s = denv.Session()
    s.add(User(user_id=41, username="rails", hashed_password=PW_HASH))
    s.commit()
    s.close()
    r = denv.web.put("/global-roles/41/train_admin", headers=denv.h("root"))
    assert r.status_code == 200
    # Linking is fine (for the bot's commands)...
    assert _link(denv, who="rails").headers["location"] == "/parametres?discord=lie"
    # ...logging in with it is not
    assert _login(denv).headers["location"] == "/login?discord=equipe"


def test_wrong_codes_are_limited(denv):
    for _ in range(10):
        r = denv.web.post("/auth/discord/exchange", json={"code": "z" * 43})
        assert r.status_code == 401
    r = denv.web.post("/auth/discord/exchange", json={"code": "z" * 43})
    assert r.status_code == 429
