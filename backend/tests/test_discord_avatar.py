"""The Discord profile picture of linked accounts, downloaded and served by
the site (crud/discord_avatar.py). Discord's CDN is replaced by a stand-in."""

import asyncio
import struct
import zlib
from dataclasses import replace

import pytest
from test_discord_auth import denv  # noqa: F401
from test_discord_auth import ALICE_DISCORD, _link, _login

from app.api import auth, preferences
from app.core import discord_oauth, settings
from app.core.discord_oauth import DiscordError
from app.crud import discord_avatar
from app.database import DiscordAccount
from bot.avatars import AvatarSync

HASH_1 = "a" * 32
HASH_2 = "a_" + "b" * 32
OTHER_ID = "200000000000000002"


def _png(width=128, height=128) -> bytes:
    """A small, valid PNG header (enough for the checks of the site)."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
    chunk += struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk + b"\x00" * 64


@pytest.fixture
def aenv(denv, monkeypatch, tmp_path):  # noqa: F811
    """denv + the preferences router, a cache folder of its own, and a CDN
    that answers a PNG for any picture (aenv.cdn lists what it was asked);
    aenv.avatar is the picture Discord gives Alice at her next login."""
    app = denv.client.app
    app.include_router(preferences.router)
    monkeypatch.setattr(settings, "AVATARS_DIR", tmp_path / "avatars")
    discord_avatar._failures.clear()
    denv.avatar = HASH_1
    denv.cdn = []
    denv.cdn_fails = False

    def identify(code):
        if code == "alice":
            return replace(ALICE_DISCORD, avatar=denv.avatar)
        raise DiscordError("HTTPError")

    def download(discord_id, avatar):
        denv.cdn.append((discord_id, avatar))
        if denv.cdn_fails:
            raise OSError("timed out")
        return _png()

    monkeypatch.setattr(discord_oauth, "identify", identify)
    monkeypatch.setattr(discord_avatar, "download", download)
    return denv


def _stored(env):
    s = env.Session()
    try:
        return s.get(DiscordAccount, 1).discord_avatar
    finally:
        s.close()


def _files(env):
    folder = settings.AVATARS_DIR
    return sorted(p.name for p in folder.glob("*")) if folder.is_dir() else []


def _avatar_url(env, who="alice"):
    return env.web.get("/users/me", headers=env.h(who)).json()["avatar_url"]


def test_the_picture_is_kept_at_link_and_served_by_the_site(aenv):
    assert _avatar_url(aenv) is None
    assert aenv.web.get("/users/1/avatar").status_code == 404
    assert _link(aenv).status_code == 303
    assert _stored(aenv) == HASH_1
    url = _avatar_url(aenv)
    assert url == f"/users/1/avatar?v={HASH_1[-12:]}"
    # The public page of the player gives it too
    r = aenv.web.get("/users/detail/1")
    assert r.json()["avatar_url"] == url
    assert aenv.web.get("/users/detail/2").json()["avatar_url"] is None
    # Downloaded once, by the server, then served from the cache
    r = aenv.web.get(url)
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.content.startswith(b"\x89PNG")
    r = aenv.web.get("/users/1/avatar")
    assert r.status_code == 200
    assert aenv.cdn == [(ALICE_DISCORD.discord_id, HASH_1)]
    assert _files(aenv) == [f"1_{HASH_1}.png"]


def test_a_new_picture_at_login_replaces_the_cached_one(aenv):
    assert _link(aenv).status_code == 303
    assert aenv.web.get("/users/1/avatar").status_code == 200
    aenv.avatar = HASH_2
    assert _login(aenv).status_code == 303
    assert _stored(aenv) == HASH_2
    assert _files(aenv) == []
    assert _avatar_url(aenv).endswith(HASH_2[-12:])
    assert aenv.web.get("/users/1/avatar").status_code == 200
    assert _files(aenv) == [f"1_{HASH_2}.png"]
    # Back to Discord's default picture: none on the site
    aenv.avatar = None
    _login(aenv)
    assert _stored(aenv) is None and _files(aenv) == []
    assert _avatar_url(aenv) is None
    assert aenv.web.get("/users/1/avatar").status_code == 404


def test_discord_unreachable_shows_no_picture_and_is_not_asked_again(aenv):
    assert _link(aenv).status_code == 303
    aenv.cdn_fails = True
    assert aenv.web.get("/users/1/avatar").status_code == 404
    assert aenv.web.get("/users/1/avatar").status_code == 404
    assert len(aenv.cdn) == 1
    assert _files(aenv) == []


def test_not_an_image_is_refused():
    assert discord_avatar._looks_like_png(_png())
    assert not discord_avatar._looks_like_png(b"<html>" + _png())
    assert not discord_avatar._looks_like_png(_png(width=0))
    assert not discord_avatar._looks_like_png(_png(height=10000))
    assert discord_avatar.valid_hash(HASH_2) == HASH_2
    for bad in ("../../etc", "A" * 32, "a" * 31, None, 12):
        assert discord_avatar.valid_hash(bad) is None


def test_a_refused_picture_is_neither_shown_nor_kept(aenv):
    assert _link(aenv).status_code == 303
    assert aenv.web.get("/users/1/avatar").status_code == 200
    r = aenv.web.get("/preferences", headers=aenv.h("alice"))
    assert r.json()["hide_discord_avatar"] is False
    r = aenv.web.put(
        "/preferences", json={"hide_discord_avatar": True}, headers=aenv.h("alice")
    )
    assert r.status_code == 200 and r.json()["hide_discord_avatar"] is True
    assert _files(aenv) == []
    assert _avatar_url(aenv) is None
    assert aenv.web.get("/users/detail/1").json()["avatar_url"] is None
    assert aenv.web.get("/users/1/avatar").status_code == 404
    r = aenv.web.put(
        "/preferences", json={"hide_discord_avatar": None}, headers=aenv.h("alice")
    )
    assert r.status_code == 422
    r = aenv.web.put(
        "/preferences", json={"hide_discord_avatar": False}, headers=aenv.h("alice")
    )
    assert r.status_code == 200
    assert aenv.web.get("/users/1/avatar").status_code == 200


def test_unlinking_forgets_the_picture(aenv):
    assert _link(aenv).status_code == 303
    assert aenv.web.get("/users/1/avatar").status_code == 200
    r = aenv.web.post(
        "/auth/discord/unlink", json={"password": "pw"}, headers=aenv.h("alice")
    )
    assert r.status_code == 204
    assert _files(aenv) == []
    assert aenv.web.get("/users/1/avatar").status_code == 404


def test_an_admin_unlinking_forgets_the_picture(aenv):
    assert _link(aenv).status_code == 303
    assert aenv.web.get("/users/1/avatar").status_code == 200
    r = aenv.web.delete("/admin/users/1/discord", headers=aenv.h("root"))
    assert r.status_code == 204
    assert _files(aenv) == []


def test_the_picture_of_a_new_account_made_with_discord(aenv, monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "300000000000000001")
    monkeypatch.setattr(discord_oauth, "is_guild_member", lambda account: True)
    auth.register_limiter.clear()

    def identify(code):
        return discord_oauth.DiscordUser(
            discord_id=OTHER_ID, username="Nouveau", avatar=HASH_2
        )

    monkeypatch.setattr(discord_oauth, "identify", identify)
    r = _login(aenv, code="new")
    assert r.headers["location"] == "/inscription/discord"
    r = aenv.web.post("/auth/discord/signup", json={"username": "nouveau"})
    assert r.status_code == 201, r.text
    s = aenv.Session()
    try:
        account = (
            s.query(DiscordAccount).filter(DiscordAccount.discord_id == OTHER_ID).one()
        )
        assert account.discord_avatar == HASH_2
    finally:
        s.close()


def test_discord_s_answer_gives_the_picture(monkeypatch):
    answers = [
        {"id": "200000000000000001", "username": "alice", "avatar": HASH_1},
        {"id": "200000000000000001", "username": "alice", "avatar": None},
    ]
    monkeypatch.setattr(discord_oauth, "_request", lambda request: answers.pop(0))
    assert discord_oauth.fetch_user("token").avatar == HASH_1
    assert discord_oauth.fetch_user("token").avatar is None


# The bot: every interaction shows the player's current picture


def test_the_bot_updates_the_picture(bot_api, aenv):
    with bot_api.make_session() as s:
        s.add(
            DiscordAccount(
                user_id=1,
                discord_id=ALICE_DISCORD.discord_id,
                discord_username="Alice#RP",
                discord_avatar=HASH_1,
            )
        )
        s.commit()
    settings.AVATARS_DIR.mkdir(parents=True)
    (settings.AVATARS_DIR / f"1_{HASH_1}.png").write_bytes(_png())
    alice = int(ALICE_DISCORD.discord_id)

    async def interactions(*seen):
        sync = AvatarSync(bot_api)
        for discord_id, avatar in seen:
            sync.seen(discord_id, avatar)
            await asyncio.gather(*sync._tasks)

    # The same picture: told once, nothing changes
    asyncio.run(interactions((alice, HASH_1), (alice, HASH_1)))
    assert bot_api.calls.count(("POST", "/internal/bot/avatars")) == 1
    assert _files(aenv) == [f"1_{HASH_1}.png"]
    # A new one: kept, the old image goes
    asyncio.run(interactions((alice, HASH_2)))
    assert _stored(aenv) == HASH_2 and _files(aenv) == []
    # Nobody linked to this Discord account: nothing kept
    asyncio.run(interactions((int(OTHER_ID), HASH_1)))
    asyncio.run(interactions((alice, None)))
    assert _stored(aenv) is None
    # Never a hash of another shape
    r = bot_api.client.post(
        "/internal/bot/avatars",
        json={"discord_id": ALICE_DISCORD.discord_id, "avatar": "../x"},
        headers={"Authorization": f"Bot {bot_api.key}"},
    )
    assert r.status_code == 422


def test_the_bot_tells_again_when_the_site_did_not_answer(bot_api):
    async def run():
        sync = AvatarSync(bot_api)
        bot_api.down = True
        sync.seen(1, HASH_1)
        await asyncio.gather(*sync._tasks)
        bot_api.down = False
        sync.seen(1, HASH_1)
        await asyncio.gather(*sync._tasks)

    asyncio.run(run())
    assert bot_api.calls.count(("POST", "/internal/bot/avatars")) == 2
