"""What links the site to the Discord server of Cube Crusader.

The bot (a process of its own, see the README) and the site share the
database and nothing else:

- the discord admins choose, on the site, which channel each feed is posted
  to (`DiscordFeedChannel`), and give each faction a channel of its own for
  its announcements (`DiscordFactionChannel`), which those who write them
  switch on or off;
- the site writes what is to be posted in `DiscordOutbox`, in the same
  transaction as the event it reports: a message exists exactly when its
  event does, and waits there while the bot is stopped;
- the bot posts the messages, keeps `DiscordGuildChannel` (the channels the
  admins can choose from) and `DiscordBotStatus` up to date.

Discord ids ("snowflakes") are stored as text: they do not fit in a
JavaScript number, and the site never computes with them.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Index, Integer,
                        String, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from ..clock import utcnow
from ..database import Base


class DiscordFeed(str, Enum):
    """What the site posts on Discord, each to a channel of its own."""

    SERVER_ANNOUNCEMENTS = "server_announcements"
    LINE_NOTICES = "line_notices"
    PUBLIC_OFFERS = "public_offers"
    # A forum channel: one post per schematic, its news in the post
    SCHEMATICS = "schematics"
    # One message, edited by the bot whenever the state of a line changes
    NETWORK_BOARD = "network_board"
    # Events of the server and the factions: announced, reminded an hour
    # before, and created as Discord events
    EVENTS = "events"
    # Posted by the bot itself, not queued: the site stopped answering, and
    # when it answers again
    SITE_STATUS = "site_status"
    # For the team only: a role given or taken back, a password reset by an
    # admin
    STAFF_ALERTS = "staff_alerts"


# Feeds posted to a forum channel (the others go to text channels)
FORUM_FEEDS = frozenset({DiscordFeed.SCHEMATICS})


class ChannelKind(str, Enum):
    TEXT = "text"
    FORUM = "forum"


class OutboxStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    # Given up after too many attempts: a discord admin may try it again
    FAILED = "failed"


class DiscordFeedChannel(Base):
    """The channel a feed goes to. No row: the feed was never set up."""

    __tablename__ = "discord_feed_channels"

    # A DiscordFeed value
    feed: Mapped[str] = mapped_column(String(30), primary_key=True)
    channel_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )


# The outbox "feed" of the announcements of a faction (not a DiscordFeed: the
# channel is the faction's, not one for the whole site)
FACTION_ANNOUNCEMENTS = "faction_announcements"


class DiscordFactionChannel(Base):
    """The channel of a faction's announcements.

    A discord admin gives it (they set who can read it on Discord); those who
    write the faction's announcements decide whether they are posted there.
    A channel belongs to one faction at most.
    """

    __tablename__ = "discord_faction_channels"
    __table_args__ = (
        UniqueConstraint("channel_id", name="uq_discord_faction_channels_channel"),
    )

    faction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("factions.faction_id", ondelete="CASCADE"), primary_key=True
    )
    channel_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # The groups of the faction's activity feed posted there too
    # (crud/discord.py JOURNAL_GROUPS); empty: none. Only a member of the
    # faction may switch them on, saying the channel is private to it.
    journal_groups: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )


class DiscordGuildChannel(Base):
    """A text or forum channel of the Discord server, as the bot last saw it."""

    __tablename__ = "discord_guild_channels"

    channel_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # The category it is filed under on Discord, if any
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Whether the bot may post there (its permissions in that channel)
    can_post: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # A ChannelKind value
    kind: Mapped[str] = mapped_column(
        String(10), default="text", server_default="text", nullable=False
    )


class DiscordThread(Base):
    """The post of a forum channel that gathers the news of one thing (a
    schematic: "schematic:12"), written by the bot when it opens the post."""

    __tablename__ = "discord_threads"

    thread_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    # The forum the post is in: a feed moved to another forum opens new posts
    channel_id: Mapped[str] = mapped_column(String(20), nullable=False)
    thread_id: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )


class DiscordLiveMessage(Base):
    """A message the bot keeps up to date instead of posting new ones (the
    network board), written by the bot: where it is, and what it shows."""

    __tablename__ = "discord_live_messages"

    # A DiscordFeed value
    name: Mapped[str] = mapped_column(String(30), primary_key=True)
    channel_id: Mapped[str] = mapped_column(String(20), nullable=False)
    message_id: Mapped[str] = mapped_column(String(20), nullable=False)
    # sha256 of what it shows: edited only when this changes
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )


class DiscordBotStatus(Base):
    """One row (id 1): is the bot running, on which server, and the key it
    calls the site's internal API with (only its SHA-256 is kept)."""

    __tablename__ = "discord_bot_status"

    status_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    guild_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    guild_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # The running bot: a second one (started by mistake) is refused
    instance_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    api_key_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    api_key_created_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )


class DiscordOutbox(Base):
    """A message waiting for the bot (or posted, or given up)."""

    __tablename__ = "discord_outbox"
    __table_args__ = (
        Index("ix_discord_outbox_status_next", "status", "next_attempt_at"),
    )

    outbox_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    feed: Mapped[str] = mapped_column(String(30), nullable=False)
    # Chosen when the event happens: changing the channel of a feed later
    # does not move what is already waiting
    channel_id: Mapped[str] = mapped_column(String(20), nullable=False)
    # What to post (title, text, author, link...), laid out by the bot
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    # An OutboxStatus value
    status: Mapped[str] = mapped_column(
        String(10), default=OutboxStatus.PENDING.value, nullable=False
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    last_error: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
