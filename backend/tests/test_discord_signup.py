"""Creating an account with Discord (no password), for members of the
Discord server, and giving it a password later (confirmed by Discord)."""

import io
import urllib.error
from urllib.parse import parse_qs, urlparse

import pytest
from test_discord_auth import _back  # noqa: F401
from test_discord_auth import (ALICE_DISCORD, OTHER_DISCORD, _link, _login,
                               _state, denv)
from test_hardening import env  # noqa: F401  (pytest fixture)

from app.api import auth, discord_auth
from app.core import discord_oauth, settings
from app.core.discord_oauth import DiscordError
from app.database import DiscordAccount, User

NEW_DISCORD = OTHER_DISCORD  # linked to no site account in these tests


@pytest.fixture
def senv(denv, monkeypatch):  # noqa: F811
    """denv + the Discord server's id; OTHER_DISCORD is a member of the
    server, ALICE_DISCORD too, anybody else is not."""
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "300000000000000001")
    members = {ALICE_DISCORD.discord_id, NEW_DISCORD.discord_id}
    monkeypatch.setattr(
        discord_oauth, "is_guild_member", lambda account: account.discord_id in members
    )
    auth.register_limiter.clear()
    denv.members = members
    return denv


def _start_signup(env):
    r = _login(env, code="other")
    assert r.headers["location"] == "/inscription/discord", r.headers["location"]
    return r


def _signup(env, username="nouveau"):
    _start_signup(env)
    return env.web.post("/auth/discord/signup", json={"username": username})


def _user(env, username):
    s = env.Session()
    try:
        return s.query(User).filter(User.username == username).one_or_none()
    finally:
        s.close()


def _bearer(r):
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# Creating the account


def test_no_signup_without_the_server_id(senv, monkeypatch):
    assert senv.web.get("/auth/discord/enabled").json()["signup"] is True
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "")
    assert senv.web.get("/auth/discord/enabled").json()["signup"] is False
    assert _login(senv, code="other").headers["location"] == "/login?discord=inconnu"


def test_only_members_of_the_server_can_sign_up(senv):
    senv.members.discard(NEW_DISCORD.discord_id)
    r = _login(senv, code="other")
    assert r.headers["location"] == "/login?discord=non-membre"
    r = senv.web.get("/auth/discord/signup")
    assert r.status_code == 401


def test_discord_unreachable_during_the_membership_check(senv, monkeypatch):
    def fail(account):
        raise DiscordError("HTTP 500")

    monkeypatch.setattr(discord_oauth, "is_guild_member", fail)
    assert _login(senv, code="other").headers["location"] == "/login?discord=erreur"


def test_signing_up_with_discord(senv):
    _start_signup(senv)
    r = senv.web.get("/auth/discord/signup")
    assert r.status_code == 200, r.text
    assert r.json() == {"discord_username": "Autre", "suggested_username": "Autre"}

    r = senv.web.post("/auth/discord/signup", json={"username": "nouveau"})
    assert r.status_code == 201, r.text
    user = _user(senv, "nouveau")
    assert user.hashed_password is None
    assert user.faction_id == 3  # "Sans Faction", like any new account
    s = senv.Session()
    link = s.get(DiscordAccount, user.user_id)
    assert link.discord_id == NEW_DISCORD.discord_id
    s.close()

    me = senv.web.get("/users/me", headers=_bearer(r))
    assert me.status_code == 200 and me.json()["has_password"] is False
    status = senv.web.get("/auth/discord/status", headers=_bearer(r)).json()
    assert status["linked"] is True and status["has_password"] is False
    # The page can't be used twice
    r = senv.web.post("/auth/discord/signup", json={"username": "encore"})
    assert r.status_code == 401
    # Logging in afterwards: with Discord only
    assert (
        _login(senv, code="other")
        .headers["location"]
        .startswith("/connexion/discord#code=")
    )
    r = senv.web.post("/auth/login", json={"username": "nouveau", "password": ""})
    assert r.status_code in (401, 422)


def test_signup_needs_the_cookie_of_discord(senv):
    r = senv.web.post("/auth/discord/signup", json={"username": "nouveau"})
    assert r.status_code == 401
    # Nor does the cookie of another step do
    senv.web.cookies.set(
        discord_auth.SIGNUP_COOKIE, "not-a-token", domain="testserver.local"
    )
    r = senv.web.post("/auth/discord/signup", json={"username": "nouveau"})
    assert r.status_code == 401
    assert _user(senv, "nouveau") is None


def test_signup_name_rules(senv):
    _start_signup(senv)
    r = senv.web.post("/auth/discord/signup", json={"username": "ALICE"})
    assert r.status_code == 409
    r = senv.web.post("/auth/discord/signup", json={"username": "   "})
    assert r.status_code == 422
    r = senv.web.post("/auth/discord/signup", json={"username": "x" * 51})
    assert r.status_code == 422


def test_the_suggested_name_is_left_out_when_taken(senv):
    s = senv.Session()
    s.add(User(user_id=60, username="autre", hashed_password="x"))
    s.commit()
    s.close()
    _start_signup(senv)
    r = senv.web.get("/auth/discord/signup")
    assert r.json()["suggested_username"] == ""


def test_a_linked_discord_account_logs_in_instead(senv):
    # Alice's Discord is linked: logging in, never a second account
    assert _link(senv).status_code == 303
    location = _login(senv).headers["location"]
    assert location.startswith("/connexion/discord#code=")


# An account without a password


def test_an_account_without_password_keeps_discord(senv):
    r = _signup(senv)
    headers = _bearer(r)
    r = senv.web.post(
        "/auth/discord/unlink", json={"password": "anything"}, headers=headers
    )
    assert r.status_code == 409
    r = senv.web.post(
        "/auth/change-password",
        json={"current_password": "", "new_password": "a-new-password"},
        headers=headers,
    )
    assert r.status_code == 409
    user = _user(senv, "nouveau")
    r = senv.web.put(f"/global-roles/{user.user_id}/admin", headers=senv.h("root"))
    assert r.status_code == 409


def test_setting_a_first_password_through_discord(senv):
    headers = _bearer(_signup(senv))
    r = senv.web.post(
        "/auth/discord/password", json={"new_password": "short"}, headers=headers
    )
    assert r.status_code == 422

    # Another Discord account than the linked one: nothing changes
    r = senv.web.post(
        "/auth/discord/password",
        json={"new_password": "a-new-password"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    r = _back(senv, "alice", _state(r.json()["url"]))
    assert r.headers["location"] == "/parametres?discord=autre-compte"
    assert _user(senv, "nouveau").hashed_password is None

    r = senv.web.post(
        "/auth/discord/password",
        json={"new_password": "a-new-password"},
        headers=headers,
    )
    r = _back(senv, "other", _state(r.json()["url"]))
    assert r.headers["location"] == "/parametres?discord=mot-de-passe"
    r = senv.web.post(
        "/auth/login", json={"username": "nouveau", "password": "a-new-password"}
    )
    assert r.status_code == 202
    # Once it has one, the password is changed the usual way
    r = senv.web.post(
        "/auth/discord/password",
        json={"new_password": "another-password"},
        headers=headers,
    )
    assert r.status_code == 409


def test_accounts_with_a_password_cannot_use_the_discord_route(senv):
    r = senv.web.post(
        "/auth/discord/password",
        json={"new_password": "a-new-password"},
        headers=senv.h("alice"),
    )
    assert r.status_code == 409


# Asking Discord whether somebody is a member


class _Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.mark.parametrize(
    "status, expected", [(200, True), (404, False), (500, DiscordError)]
)
def test_membership_check(monkeypatch, status, expected):
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "300000000000000001")
    account = discord_oauth.DiscordUser("200000000000000002", "Autre", "user-token")
    seen = []

    def urlopen(request, timeout):
        seen.append(request)
        if status != 200:
            raise urllib.error.HTTPError(request.full_url, status, "x", {}, None)
        return _Answer(b'{"user": {"id": "1"}}')

    monkeypatch.setattr(discord_oauth.urllib.request, "urlopen", urlopen)
    if expected is DiscordError:
        with pytest.raises(DiscordError):
            discord_oauth.is_guild_member(account)
    else:
        assert discord_oauth.is_guild_member(account) is expected
    assert seen[0].full_url.endswith("/users/@me/guilds/300000000000000001/member")
    # The player's own token, never a bot's
    assert seen[0].get_header("Authorization") == "Bearer user-token"
    assert "user-token" not in repr(account)


def test_no_membership_check_without_a_token_or_a_server(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "300000000000000001")
    with pytest.raises(DiscordError):
        discord_oauth.is_guild_member(discord_oauth.DiscordUser("2", "x"))
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "")
    with pytest.raises(DiscordError):
        discord_oauth.is_guild_member(discord_oauth.DiscordUser("2", "x", "t"))


def test_logging_in_asks_for_the_membership_scope_only_when_signing_up_is_on(
    senv, monkeypatch
):
    def scope():
        r = senv.web.get("/auth/discord/login")
        return parse_qs(urlparse(r.headers["location"]).query)["scope"]

    assert scope() == ["identify guilds.members.read"]
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "")
    assert scope() == ["identify"]
