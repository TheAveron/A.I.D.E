"""The Discord bot, without Discord: its settings, the outbox it empties
through the site's internal API, the channels it reports, and what its
messages look like."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace

import discord
import pytest
from sqlalchemy.orm import sessionmaker

from app.crud import discord_bot as crud_bot
from app.database import (DiscordBotStatus, DiscordGuildChannel, DiscordOutbox,
                          DiscordThread, Faction)
from app.database.clock import utcnow
from bot.client import Courier
from bot.config import ConfigError, load_config
from bot.embeds import BLUE, ORANGE, build_embed

SITE = "https://aide.example"
TOKEN = "fake-token-never-printed"
KEY = "fake-key-never-printed"
GUILD = "100000000000000000"
SETTINGS = {
    "DISCORD_BOT_TOKEN": TOKEN,
    "DISCORD_GUILD_ID": GUILD,
    "AIDE_BOT_API_KEY": KEY,
}


@pytest.fixture
def make_session(db_engine):
    return sessionmaker(bind=db_engine, autocommit=False, autoflush=False)


def _queue(make_session, **kw):
    values = {
        "feed": "line_notices",
        "channel_id": "100000000000000002",
        "payload": {"type": "test", "title": "Essai", "text": "", "path": "/"},
        "status": "pending",
        "attempts": 0,
        "next_attempt_at": utcnow() - timedelta(seconds=1),
    }
    values.update(kw)
    with make_session() as db:
        row = DiscordOutbox(**values)
        db.add(row)
        db.commit()
        return row.outbox_id


def _row(make_session, outbox_id):
    with make_session() as db:
        row = db.get(DiscordOutbox, outbox_id)
        db.expunge(row)
        return row


def _failed(make_session, outbox_id, error, permanent):
    with make_session() as db:
        status = crud_bot.mark_failed(db, outbox_id, error, permanent)
        db.commit()
        return status


# Settings


def test_the_settings_come_from_the_environment():
    config = load_config({**SETTINGS, "AIDE_SITE_URL": SITE + "/"})
    assert config.guild_id == int(GUILD) and config.site_url == SITE
    assert config.api_url == "http://127.0.0.1:8000" and config.api_key == KEY
    # Neither the token nor the key ever shows
    for secret in (TOKEN, KEY):
        assert secret not in repr(config) and secret not in str(config)


def test_bad_settings_stop_the_bot():
    with pytest.raises(ConfigError, match="TOKEN"):
        load_config({"DISCORD_GUILD_ID": GUILD})
    with pytest.raises(ConfigError, match="GUILD"):
        load_config({**SETTINGS, "DISCORD_GUILD_ID": "cube"})
    with pytest.raises(ConfigError, match="SITE_URL"):
        load_config({**SETTINGS, "AIDE_SITE_URL": "javascript:alert(1)"})
    with pytest.raises(ConfigError, match="AIDE_BOT_API_KEY"):
        load_config({"DISCORD_BOT_TOKEN": TOKEN, "DISCORD_GUILD_ID": GUILD})
    with pytest.raises(ConfigError, match="AIDE_API_URL"):
        load_config({**SETTINGS, "AIDE_API_URL": "file:///etc"})
    with pytest.raises(ConfigError, match="ALERT"):
        load_config({**SETTINGS, "DISCORD_ALERT_CHANNEL_ID": "général"})
    config = load_config(SETTINGS)
    assert config.site_url == "https://cubecrusader.serveminecraft.net"
    assert config.alert_channel_id is None


# The outbox (the site's side: crud/discord_bot.py, through the API)


def test_only_pending_messages_whose_time_has_come(bot_api):
    make_session = bot_api.make_session
    first = _queue(make_session)
    _queue(make_session, next_attempt_at=utcnow() + timedelta(minutes=5))
    _queue(make_session, status="sent")
    _queue(make_session, status="failed")
    second = _queue(make_session)
    due = asyncio.run(bot_api.call("GET", "/internal/bot/outbox"))
    assert [m["outbox_id"] for m in due] == [first, second]
    assert due[0]["channel_id"] == "100000000000000002"


def test_a_failure_is_tried_again_later_then_given_up(make_session):
    outbox_id = _queue(make_session)
    assert _failed(make_session, outbox_id, "503", False) == "pending"
    row = _row(make_session, outbox_id)
    assert row.attempts == 1 and row.last_error == "503"
    assert row.next_attempt_at > utcnow() + timedelta(seconds=20)
    for _ in range(crud_bot.MAX_ATTEMPTS - 2):
        _failed(make_session, outbox_id, "503", False)
    assert _row(make_session, outbox_id).status == "pending"
    assert _failed(make_session, outbox_id, "503", False) == "failed"
    assert _row(make_session, outbox_id).attempts == crud_bot.MAX_ATTEMPTS


def test_the_wait_doubles_up_to_an_hour():
    assert crud_bot.retry_delay(1) == timedelta(seconds=30)
    assert crud_bot.retry_delay(2) == timedelta(minutes=1)
    assert crud_bot.retry_delay(4) == timedelta(minutes=4)
    assert crud_bot.retry_delay(20) == timedelta(hours=1)


def test_a_permanent_failure_is_given_up_at_once(make_session):
    outbox_id = _queue(make_session)
    assert _failed(make_session, outbox_id, "x" * 400, True) == "failed"
    assert len(_row(make_session, outbox_id).last_error) == 300


def test_sent_messages_are_purged_after_30_days_when_the_bot_reports(bot_api):
    make_session = bot_api.make_session
    old = _queue(make_session, status="sent", sent_at=utcnow() - timedelta(days=31))
    recent = _queue(make_session, status="sent", sent_at=utcnow())
    failed = _queue(make_session, status="failed")
    asyncio.run(
        bot_api.call("POST", "/internal/bot/status", json={"instance_id": "a" * 32})
    )
    with make_session() as db:
        left = {r.outbox_id for r in db.query(DiscordOutbox)}
    assert left == {recent, failed} and old not in left


def _channel(channel_id, name, category, position, can_post, kind="text"):
    return {
        "channel_id": str(channel_id),
        "name": name,
        "category": category,
        "position": position,
        "can_post": can_post,
        "kind": kind,
    }


def test_the_status_and_the_channels_reach_the_site(bot_api):
    status = {"instance_id": "a" * 32, "guild_id": GUILD, "guild_name": "Cube"}
    answer = asyncio.run(bot_api.call("POST", "/internal/bot/status", json=status))
    assert answer == {"site_status_channel_id": None, "schematics_forum_id": None}
    channels = [
        _channel(1000000000000000001, "annonces", None, 0, True),
        _channel(1000000000000000002, "staff", "Équipe", 1, False),
    ]
    asyncio.run(bot_api.call("PUT", "/internal/bot/channels", json=channels))
    # A channel deleted on Discord leaves the list, a renamed one follows
    channels = [
        _channel(1000000000000000001, "annonces-rp", None, 0, True),
        _channel(1000000000000000003, "schematics", None, 2, True, "forum"),
    ]
    asyncio.run(bot_api.call("PUT", "/internal/bot/channels", json=channels))
    with bot_api.make_session() as db:
        row = db.get(DiscordBotStatus, 1)
        assert row.guild_name == "Cube" and row.guild_id == GUILD
        rows = db.query(DiscordGuildChannel).order_by(DiscordGuildChannel.channel_id)
        assert [(c.channel_id, c.name, c.kind) for c in rows] == [
            ("1000000000000000001", "annonces-rp", "text"),
            ("1000000000000000003", "schematics", "forum"),
        ]


def test_only_one_bot_at_a_time(bot_api):
    from bot.api import ApiRefused

    first = {"instance_id": "a" * 32}
    second = {"instance_id": "b" * 32}
    asyncio.run(bot_api.call("POST", "/internal/bot/status", json=first))
    with pytest.raises(ApiRefused) as refused:
        asyncio.run(bot_api.call("POST", "/internal/bot/status", json=second))
    assert refused.value.status == 409
    # The first one stops: the second may start at once
    asyncio.run(bot_api.call("POST", "/internal/bot/stopped", json=first))
    asyncio.run(bot_api.call("POST", "/internal/bot/status", json=second))
    # A bot that stopped without saying so is replaced after 3 minutes
    with bot_api.make_session() as db:
        db.get(DiscordBotStatus, 1).last_seen_at = utcnow() - timedelta(minutes=4)
        db.commit()
    asyncio.run(bot_api.call("POST", "/internal/bot/status", json=first))


# Posting


class FakeChannel:
    def __init__(self, error=None):
        self.sent = []
        self.error = error

    async def send(self, **kw):
        if self.error:
            raise self.error
        self.sent.append(kw)


def _http_error(cls, status):
    response = SimpleNamespace(status=status, reason="x")
    return cls(response, "Discord said no")


def _courier(api, channel):
    async def find(channel_id):
        return channel

    return Courier(api, SITE, find)


def test_the_courier_posts_without_mentions(bot_api):
    outbox_id = _queue(
        bot_api.make_session,
        payload={"type": "announcement", "title": "@everyone ouvert", "path": "/"},
    )
    channel = FakeChannel()
    assert asyncio.run(_courier(bot_api, channel).run_once()) == 1
    ((sent),) = channel.sent
    assert sent["embed"].title == "@everyone ouvert"
    mentions = sent["allowed_mentions"]
    assert not (mentions.everyone or mentions.users or mentions.roles)
    row = _row(bot_api.make_session, outbox_id)
    assert row.status == "sent" and row.sent_at is not None
    assert asyncio.run(_courier(bot_api, channel).run_once()) == 0


@pytest.mark.parametrize(
    "error, status",
    [
        (_http_error(discord.Forbidden, 403), "failed"),
        (_http_error(discord.NotFound, 404), "failed"),
        (_http_error(discord.HTTPException, 400), "failed"),
        (_http_error(discord.DiscordServerError, 503), "pending"),
        (asyncio.TimeoutError(), "pending"),
    ],
)
def test_what_the_courier_does_of_an_error(bot_api, error, status):
    outbox_id = _queue(bot_api.make_session)
    channel = FakeChannel(error)
    assert asyncio.run(_courier(bot_api, channel).run_once()) == 0
    row = _row(bot_api.make_session, outbox_id)
    assert row.status == status and row.attempts == 1 and row.last_error


def test_a_channel_that_is_gone_gives_the_message_up(bot_api):
    outbox_id = _queue(bot_api.make_session)
    assert asyncio.run(_courier(bot_api, None).run_once()) == 0
    row = _row(bot_api.make_session, outbox_id)
    assert row.status == "failed" and "not found" in row.last_error


def test_a_faction_message_shows_its_current_emblem(bot_api):
    with bot_api.make_session() as db:
        db.add(Faction(faction_id=5, name="Nord", is_approved=True, emblem_token="abc"))
        db.commit()
    _queue(
        bot_api.make_session,
        payload={
            "type": "faction_announcement",
            "title": "Réunion",
            "path": "/faction/5",
            "faction": {"faction_id": 5, "name": "Nord", "color": "#3b82f6"},
        },
    )
    channel = FakeChannel()
    asyncio.run(_courier(bot_api, channel).run_once())
    embed = channel.sent[0]["embed"]
    assert embed.thumbnail.url == f"{SITE}/factions/emblem/5?v=abc"
    assert embed.color.value == 0x3B82F6


# What a message looks like


def test_an_announcement_is_signed_and_links_to_the_site():
    embed = build_embed(
        {
            "type": "announcement",
            "title": "Mise à jour",
            "text": "Redémarrage à 21 h",
            "path": "/",
            "author": {"user_id": 4, "username": "Averon"},
            "ends_at": "2026-12-10T20:00:00",
        },
        SITE,
    )
    assert embed.url == SITE + "/"
    assert embed.author.name == "Averon" and embed.author.url == SITE + "/user/4"
    assert embed.description == "Redémarrage à 21 h"
    ((field),) = embed.fields
    assert field.name == "Fin" and field.value == "<t:1796932800:f>"
    assert embed.footer.text == "A.I.D.E · Cube Crusader"


def test_line_notices_and_offers_have_their_colours():
    notice = build_embed(
        {"type": "line_notice", "title": "Ligne A", "status": "DISRUPTED"}, SITE
    )
    assert notice.color.value == ORANGE
    closed = build_embed(
        {"type": "line_notice_closed", "title": "Ligne A", "status": "NORMAL"}, SITE
    )
    assert closed.title == "✅ Ligne A : retour à la normale"
    offer = build_embed(
        {
            "type": "offer",
            "title": "Vente : épée",
            "offer_type": "SELL",
            "fields": [{"name": "Quantité", "value": "10"}],
        },
        SITE,
    )
    assert offer.color.value == BLUE
    assert [(f.name, f.value) for f in offer.fields] == [("Quantité", "10")]


def test_long_or_odd_text_stays_within_discord_limits():
    embed = build_embed(
        {
            "type": "faction_announcement",
            "title": "x" * 400,
            "text": "y" * 5000,
            "faction": {"faction_id": 1, "name": "[a](https://evil)", "color": "red"},
        },
        SITE,
    )
    assert len(embed.title) == 256 and len(embed.description) == 4096
    # The faction's name is shown, not read as a link of its own
    assert embed.fields[0].value.startswith(
        "[\\[a\\]\\(https://evil\\)](https://aide.example/faction/1)"
    )
    assert embed.color.value != 0  # an unusable colour falls back to green


# Forum channels (the schematics feed)

FORUM = 100000000000000050


class FakeForum:
    type = discord.ChannelType.forum
    id = FORUM

    def __init__(self):
        self.posts = []
        self.next_id = 700

    async def create_thread(self, **kw):
        self.posts.append(kw)
        self.next_id += 1
        return SimpleNamespace(thread=SimpleNamespace(id=self.next_id))


def _forum_courier(api, forum, threads):
    async def find(channel_id):
        if channel_id == FORUM:
            return forum
        if channel_id in threads:
            return threads[channel_id]
        raise _http_error(discord.NotFound, 404)

    return Courier(api, SITE, find)


def _schematic_news(make_session, title, key="schematic:12"):
    return _queue(
        make_session,
        feed="schematics",
        channel_id=str(FORUM),
        payload={
            "type": "schematic",
            "title": title,
            "path": "/schematique/12",
            "thread": {"key": key, "name": "Gare de passage"},
        },
    )


def _thread_of(make_session, key, channel_id):
    with make_session() as db:
        return crud_bot.thread_of(db, key, str(channel_id))


def _save_thread(make_session, key, channel_id, thread_id):
    with make_session() as db:
        crud_bot.save_thread(db, key, str(channel_id), str(thread_id))
        db.commit()


def test_a_schematic_opens_a_forum_post_then_writes_in_it(bot_api):
    make_session = bot_api.make_session
    forum, threads = FakeForum(), {}
    courier = _forum_courier(bot_api, forum, threads)
    _schematic_news(make_session, "Nouveau")
    assert asyncio.run(courier.run_once()) == 1
    ((post),) = forum.posts
    assert post["name"] == "Gare de passage"
    assert post["embed"].title == "Nouveau"
    assert not post["allowed_mentions"].everyone
    assert _thread_of(make_session, "schematic:12", FORUM) == "701"

    # The next news goes in that post
    threads[701] = FakeChannel()
    _schematic_news(make_session, "Version 2")
    assert asyncio.run(courier.run_once()) == 1
    assert len(forum.posts) == 1
    assert threads[701].sent[0]["embed"].title == "Version 2"


def test_a_deleted_forum_post_is_opened_again(bot_api):
    make_session = bot_api.make_session
    forum = FakeForum()
    _save_thread(make_session, "schematic:12", FORUM, 650)  # gone
    _schematic_news(make_session, "Badge")
    assert asyncio.run(_forum_courier(bot_api, forum, {}).run_once()) == 1
    assert len(forum.posts) == 1
    assert _thread_of(make_session, "schematic:12", FORUM) == "701"


def test_a_post_of_another_forum_is_not_reused(make_session):
    _save_thread(make_session, "schematic:12", 999, 650)
    assert _thread_of(make_session, "schematic:12", FORUM) is None


def test_a_test_message_opens_a_post_of_its_own(bot_api):
    make_session = bot_api.make_session
    forum = FakeForum()
    _queue(
        make_session,
        feed="schematics",
        channel_id=str(FORUM),
        payload={
            "type": "test",
            "title": "Message de test",
            "path": "/",
            "thread": {"key": None, "name": "Message de test"},
        },
    )
    assert asyncio.run(_forum_courier(bot_api, forum, {}).run_once()) == 1
    assert forum.posts[0]["name"] == "Message de test"
    with make_session() as db:
        assert db.query(DiscordThread).count() == 0


@pytest.mark.parametrize("error", ["unavailable", "refused"])
def test_a_channel_change_while_the_site_is_down_is_only_logged(error, caplog):
    """A Discord event must not end in a traceback when the site does not
    answer: the status loop sends the channels again later."""
    from types import MethodType, SimpleNamespace

    from bot.api import ApiRefused, ApiUnavailable
    from bot.client import AideBot

    async def failing_sync():
        if error == "unavailable":
            raise ApiUnavailable("ClientConnectorError")
        raise ApiRefused("HTTP 403", 403)

    bot = SimpleNamespace(_sync=failing_sync)
    bot._sync_soon = MethodType(AideBot._sync_soon, bot)
    with caplog.at_level("WARNING", logger="aide.bot"):
        asyncio.run(AideBot.on_guild_channel_create(bot, None))
        asyncio.run(AideBot.on_guild_channel_update(bot, None, None))
        asyncio.run(AideBot.on_guild_channel_delete(bot, None))
        asyncio.run(AideBot.on_guild_role_update(bot, None, None))
    assert len([r for r in caplog.records if "Channels not sent" in r.message]) == 4
