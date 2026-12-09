"""The network board: one message the bot keeps up to date (bot/board.py),
with what the site says it must show (crud/discord_bot.py)."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace

import discord
import pytest

from app.crud.discord_bot import board_content
from app.database import (DiscordFeedChannel, DiscordLiveMessage, Line,
                          LineNotice)
from app.database.clock import utcnow
from bot.board import Board
from bot.embeds import GREEN, RED

SITE = "https://aide.example"
CHANNEL, OTHER = 100000000000000010, 100000000000000011


def _not_found():
    return discord.NotFound(SimpleNamespace(status=404, reason="x"), "gone")


class FakeMessage:
    def __init__(self, channel, message_id):
        self.channel, self.id = channel, message_id

    async def edit(self, **kw):
        if self.id in self.channel.deleted:
            raise _not_found()
        self.channel.edits.append((self.id, kw))

    async def delete(self):
        self.channel.deleted.add(self.id)


class FakeChannel:
    def __init__(self, channel_id):
        self.id = channel_id
        self.sent, self.edits, self.deleted = [], [], set()

    async def send(self, **kw):
        self.sent.append(kw)
        return SimpleNamespace(id=self.id * 10 + len(self.sent))

    def get_partial_message(self, message_id):
        return FakeMessage(self, message_id)


@pytest.fixture
def board(bot_api):
    make_session = bot_api.make_session
    channels = {CHANNEL: FakeChannel(CHANNEL), OTHER: FakeChannel(OTHER)}

    async def find(channel_id):
        return channels.get(channel_id)

    with make_session() as db:
        db.add(Line(line_id=1, code="A", name="Ligne A"))
        db.add(Line(line_id=2, code="B"))
        db.commit()
    b = Board(bot_api, SITE, find)
    b.channels = channels
    b.make = make_session
    return b


def _point(board, channel_id=CHANNEL, enabled=True):
    with board.make() as db:
        row = db.get(DiscordFeedChannel, "network_board")
        if row is None:
            row = DiscordFeedChannel(feed="network_board")
            db.add(row)
        row.channel_id = str(channel_id)
        row.enabled = enabled
        db.commit()


def _notice(board, line_id=1, status="CLOSED", **kw):
    with board.make() as db:
        values = {
            "line_id": line_id,
            "status": status,
            "message": "Pont effondré",
            "starts_at": utcnow() - timedelta(minutes=1),
        }
        values.update(kw)
        notice = LineNotice(**values)
        db.add(notice)
        db.commit()
        return notice.notice_id


def _refresh(board):
    return asyncio.run(board.refresh())


def test_the_board_shows_every_line_and_its_worst_notice(board):
    _notice(board, status="DISRUPTED", message="Retards")
    _notice(board, status="CLOSED", ends_at=utcnow() + timedelta(hours=2))
    _notice(board, line_id=2, status="WORKS", starts_at=utcnow() + timedelta(days=1))
    with board.make() as db:
        content = board_content(db)
    assert content["state"] == "CLOSED"
    first, *rest = content["text"].split("\n")
    assert first == "🔴 **A** · Ligne A : Fermé"
    assert "↳ Retards" in rest[0] and "↳ Pont effondré (jusqu'à <t:" in rest[1]
    assert rest[2] == "🟢 **B** : Normal"
    (later,) = content["later"]
    assert later.startswith("🟡 B : Travaux à partir du <t:")


def test_nothing_happens_while_it_is_switched_off(board):
    assert _refresh(board) == "off"
    _point(board, enabled=False)
    assert _refresh(board) == "off"
    assert board.channels[CHANNEL].sent == []


def test_posted_once_then_edited_only_when_something_changes(board):
    _point(board)
    assert _refresh(board) == "posted"
    channel = board.channels[CHANNEL]
    ((sent),) = channel.sent
    embed = sent["embed"]
    assert embed.title == "🚆 État du réseau" and embed.colour.value == GREEN
    assert embed.url == SITE + "/lines"
    assert not sent["allowed_mentions"].everyone
    assert _refresh(board) == "same"
    _notice(board)
    assert _refresh(board) == "edited"
    ((message_id, kw),) = channel.edits
    assert message_id == CHANNEL * 10 + 1
    assert kw["embed"].colour.value == RED
    assert len(channel.sent) == 1
    # A notice reaching its end changes the board without any event
    with board.make() as db:
        notice = db.query(LineNotice).one()
        notice.ends_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert _refresh(board) == "edited"
    assert channel.edits[-1][1]["embed"].colour.value == GREEN


def test_a_deleted_board_is_posted_again(board):
    _point(board)
    _refresh(board)
    channel = board.channels[CHANNEL]
    channel.deleted.add(CHANNEL * 10 + 1)
    _notice(board)
    assert _refresh(board) == "posted"
    assert len(channel.sent) == 2
    with board.make() as db:
        assert db.get(DiscordLiveMessage, "network_board").message_id == str(
            CHANNEL * 10 + 2
        )


def test_a_board_moved_elsewhere_leaves_the_old_channel(board):
    _point(board)
    _refresh(board)
    _point(board, OTHER)
    assert _refresh(board) == "posted"
    assert CHANNEL * 10 + 1 in board.channels[CHANNEL].deleted
    assert len(board.channels[OTHER].sent) == 1
    # Switched off: the message goes too
    _point(board, OTHER, enabled=False)
    assert _refresh(board) == "removed"
    assert OTHER * 10 + 1 in board.channels[OTHER].deleted
    with board.make() as db:
        assert db.query(DiscordLiveMessage).count() == 0
    assert _refresh(board) == "off"


def test_a_long_network_stays_within_discord_limits(board):
    with board.make() as db:
        for i in range(3, 80):
            db.add(Line(line_id=i, code=f"{i:02d}", name="n" * 60))
        db.commit()
    for i in range(3, 80):
        _notice(board, line_id=i, message="x" * 500)
    with board.make() as db:
        content = board_content(db)
    assert len(content["text"]) <= 4096
    assert content["text"].endswith("autre(s) ligne(s) sur le site.")
