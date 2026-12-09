"""The schematics feed: a forum channel, one post per schematic."""

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)
from test_schematics import senv, structure  # noqa: F401  (pytest fixture)

from app.api import discord
from app.database import (DiscordFeedChannel, DiscordGuildChannel,
                          DiscordOutbox, User)

FORUM = "100000000000000050"
TEXT = "100000000000000051"


@pytest.fixture
def fenv(senv):  # noqa: F811
    """senv + Discord: a forum and a text channel, "disco" a discord admin."""
    senv.client.app.include_router(discord.router)
    s = senv.Session()
    s.add(User(user_id=60, username="disco", hashed_password=PW_HASH))
    s.add_all(
        [
            DiscordGuildChannel(channel_id=FORUM, name="schematics", kind="forum"),
            DiscordGuildChannel(channel_id=TEXT, name="général"),
        ]
    )
    s.commit()
    s.close()
    r = senv.client.put("/global-roles/60/discord_admin", headers=senv.h("root"))
    assert r.status_code == 200, r.text

    def feed(name, channel_id, enabled=True):
        return senv.client.put(
            f"/discord/feeds/{name}",
            json={"channel_id": channel_id, "enabled": enabled},
            headers=senv.h("disco"),
        )

    senv.feed = feed
    return senv


def _payloads(env):
    s = env.Session()
    try:
        return [
            (m.channel_id, m.payload)
            for m in s.query(DiscordOutbox).order_by(DiscordOutbox.outbox_id)
        ]
    finally:
        s.close()


def test_the_schematics_feed_takes_a_forum_and_only_a_forum(fenv):
    r = fenv.feed("schematics", TEXT)
    assert r.status_code == 422 and "forum" in r.json()["detail"]
    r = fenv.feed("server_announcements", FORUM)
    assert r.status_code == 422
    r = fenv.feed("schematics", FORUM)
    assert r.status_code == 200, r.text
    settings = fenv.client.get("/discord/settings", headers=fenv.h("disco")).json()
    kinds = {c["channel_id"]: c["kind"] for c in settings["channels"]}
    assert kinds == {FORUM: "forum", TEXT: "text"}


def test_a_schematic_and_its_news_share_a_post(fenv):
    assert fenv.feed("schematics", FORUM).status_code == 200
    r = fenv.upload(title="Gare de passage", description="Deux voies.")
    assert r.status_code == 201, r.text
    sid = r.json()["schematic_id"]
    r = fenv.client.post(
        f"/schematics/{sid}/versions",
        data={"comment": "Quais plus longs"},
        files={
            "file": ("v2.nbt", structure(size=(4, 4, 4)), "application/octet-stream")
        },
        headers=fenv.h("alice"),
    )
    assert r.status_code == 201, r.text
    for _ in range(2):  # given twice: one news only
        r = fenv.client.put(
            f"/schematics/{sid}/versions/2/compliance",
            json={"compliant": True},
            headers=fenv.h("rails"),
        )
        assert r.status_code == 200, r.text

    posts = _payloads(fenv)
    assert [p["type"] for _, p in posts] == [
        "schematic",
        "schematic_version",
        "schematic_compliant",
    ]
    assert {channel for channel, _ in posts} == {FORUM}
    assert {p["thread"]["key"] for _, p in posts} == {f"schematic:{sid}"}
    first = posts[0][1]
    assert first["thread"]["name"] == "Gare de passage"
    assert first["text"] == "Deux voies."
    assert first["path"] == f"/schematique/{sid}"
    assert first["author"]["username"] == "alice"
    assert posts[1][1]["text"] == "Quais plus longs"
    assert posts[2][1]["author"]["username"] == "rails"


def test_nothing_is_queued_while_the_feed_is_off(fenv):
    assert fenv.feed("schematics", FORUM, enabled=False).status_code == 200
    assert fenv.upload().status_code == 201
    assert _payloads(fenv) == []


def test_a_test_message_in_the_forum_opens_its_own_post(fenv):
    assert fenv.feed("schematics", FORUM).status_code == 200
    r = fenv.client.post("/discord/feeds/schematics/test", headers=fenv.h("disco"))
    assert r.status_code in (200, 201, 202, 204), r.text
    ((_, payload),) = _payloads(fenv)
    assert payload["thread"] == {"key": None, "name": "Message de test"}
