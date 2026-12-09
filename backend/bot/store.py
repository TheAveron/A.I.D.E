"""What the bot reads and writes in the database (synchronous: the client
runs these functions in a thread, see client.py).

Every function opens its own short session: the bot keeps no transaction
open while it talks to Discord.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Callable, Iterable, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import (DiscordBotStatus, DiscordGuildChannel, DiscordOutbox,
                          DiscordThread, Faction, OutboxStatus)
from app.database.clock import utcnow

# A message is tried this many times, then left to the discord admins
# (who can send it again from the site)
MAX_ATTEMPTS = 8
# Wait before the next attempt: 30 s, 1 min, 2 min... up to an hour
FIRST_DELAY = timedelta(seconds=30)
LONGEST_DELAY = timedelta(hours=1)
# Messages posted are kept a while (to see what went out), then deleted
KEEP_SENT = timedelta(days=30)
# How many messages one round of the loop posts
BATCH = 20

# Held by the running bot for as long as it runs: a second one (started by
# mistake in another window) stops instead of posting everything twice
LOCK_KEY = 0x41494445  # "AIDE"


@dataclass(frozen=True)
class Message:
    """A message to post, detached from its session."""

    outbox_id: int
    channel_id: int
    payload: dict[str, Any]
    attempts: int
    feed: str = ""


@dataclass(frozen=True)
class SeenChannel:
    """A text channel of the server, as the bot sees it."""

    channel_id: int
    name: str
    category: Optional[str]
    position: int
    can_post: bool
    kind: str = "text"  # or "forum"


SessionFactory = Callable[[], Session]


def take_lock(session: Session) -> bool:
    """Whether this bot is the only one running (keep `session` open)."""
    return bool(
        session.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}
        ).scalar()
    )


def due_messages(make_session: SessionFactory, limit: int = BATCH) -> list[Message]:
    """The messages waiting whose time has come, oldest first."""
    with make_session() as db:
        rows = (
            db.query(DiscordOutbox)
            .filter(
                DiscordOutbox.status == OutboxStatus.PENDING.value,
                DiscordOutbox.next_attempt_at <= utcnow(),
            )
            .order_by(DiscordOutbox.outbox_id)
            .limit(limit)
            .all()
        )
        return [
            Message(
                outbox_id=row.outbox_id,
                channel_id=int(row.channel_id),
                payload=dict(row.payload),
                attempts=row.attempts,
                feed=row.feed,
            )
            for row in rows
        ]


def emblem_tokens(
    make_session: SessionFactory, faction_ids: Iterable[int]
) -> dict[int, str]:
    """The current emblem of these factions (it may have changed since the
    message was queued)."""
    ids = list(set(faction_ids))
    if not ids:
        return {}
    with make_session() as db:
        return {
            faction_id: token
            for faction_id, token in db.query(Faction.faction_id, Faction.emblem_token)
            .filter(Faction.faction_id.in_(ids), Faction.emblem_token.isnot(None))
            .all()
        }


def mark_sent(make_session: SessionFactory, outbox_id: int) -> None:
    with make_session() as db:
        row = db.get(DiscordOutbox, outbox_id)
        if row is None:
            return
        row.status = OutboxStatus.SENT.value
        row.sent_at = utcnow()
        row.attempts += 1
        row.last_error = None
        db.commit()


def retry_delay(attempts: int) -> timedelta:
    """How long to wait after the `attempts`-th failure."""
    return min(FIRST_DELAY * (2 ** max(attempts - 1, 0)), LONGEST_DELAY)


def mark_failed(
    make_session: SessionFactory, outbox_id: int, error: str, permanent: bool
) -> str:
    """Count a failure; give up after MAX_ATTEMPTS, or at once when trying
    again cannot help (the channel is gone, the bot may not post there).
    Returns the new status."""
    with make_session() as db:
        row = db.get(DiscordOutbox, outbox_id)
        if row is None:
            return OutboxStatus.FAILED.value
        row.attempts += 1
        row.last_error = error[:300]
        if permanent or row.attempts >= MAX_ATTEMPTS:
            row.status = OutboxStatus.FAILED.value
        else:
            row.next_attempt_at = utcnow() + retry_delay(row.attempts)
        db.commit()
        return row.status


def purge_sent(make_session: SessionFactory) -> int:
    with make_session() as db:
        count = (
            db.query(DiscordOutbox)
            .filter(
                DiscordOutbox.status == OutboxStatus.SENT.value,
                DiscordOutbox.sent_at < utcnow() - KEEP_SENT,
            )
            .delete(synchronize_session=False)
        )
        db.commit()
        return count


def report_status(
    make_session: SessionFactory, guild_id: Optional[int], guild_name: Optional[str]
) -> None:
    """Tell the site the bot is running (the admin tab shows it)."""
    with make_session() as db:
        row = db.get(DiscordBotStatus, 1)
        if row is None:
            row = DiscordBotStatus(status_id=1)
            db.add(row)
        row.guild_id = str(guild_id) if guild_id is not None else None
        row.guild_name = guild_name[:100] if guild_name else None
        row.last_seen_at = utcnow()
        db.commit()


def sync_channels(
    make_session: SessionFactory, channels: Iterable[SeenChannel]
) -> None:
    """Replace the list of channels the discord admins choose from."""
    seen = {str(c.channel_id): c for c in channels}
    with make_session() as db:
        for row in db.query(DiscordGuildChannel).all():
            if row.channel_id not in seen:
                db.delete(row)
        for channel_id, channel in seen.items():
            row = db.get(DiscordGuildChannel, channel_id)
            if row is None:
                row = DiscordGuildChannel(channel_id=channel_id)
                db.add(row)
            row.name = channel.name[:100]
            row.category = channel.category[:100] if channel.category else None
            row.position = channel.position
            row.can_post = channel.can_post
            row.kind = channel.kind
        db.commit()


def thread_of(make_session: SessionFactory, key: str, channel_id: int) -> Optional[int]:
    """The forum post already opened for `key` in this forum, if any."""
    with make_session() as db:
        row = db.get(DiscordThread, key)
        if row is None or row.channel_id != str(channel_id):
            return None
        return int(row.thread_id)


def save_thread(
    make_session: SessionFactory, key: str, channel_id: int, thread_id: int
) -> None:
    with make_session() as db:
        row = db.get(DiscordThread, key)
        if row is None:
            row = DiscordThread(thread_key=key)
            db.add(row)
        row.channel_id = str(channel_id)
        row.thread_id = str(thread_id)
        row.created_at = utcnow()
        db.commit()
