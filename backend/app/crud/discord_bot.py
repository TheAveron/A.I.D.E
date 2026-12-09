"""What the Discord bot asks the site for, through the internal API
(api/bot_internal.py): the messages to post, the channels it sees, the
network board, the Discord events. The bot itself holds no database access.

Every function takes the request's session; the route commits.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

from sqlalchemy.orm import Session

from ..database import (DiscordBotStatus, DiscordFeed, DiscordFeedChannel,
                        DiscordGuildChannel, DiscordLiveMessage, DiscordOutbox,
                        DiscordThread, Faction, Line, OutboxStatus,
                        ServerEvent)
from ..database.clock import utcnow
from . import discord as crud_discord
from . import line_notice as crud_notice

# A message is tried this many times, then left to the discord admins
# (who can send it again from the site)
MAX_ATTEMPTS = 8
# Wait before the next attempt: 30 s, 1 min, 2 min... up to an hour
FIRST_DELAY = timedelta(seconds=30)
LONGEST_DELAY = timedelta(hours=1)
# Messages posted are kept a while (to see what went out), then deleted
KEEP_SENT = timedelta(days=30)
# How many messages one round of the bot posts at most
BATCH = 20


class OtherInstance(Exception):
    """Another bot is running: this one must stop."""


# The bot's status


def report_status(
    db: Session,
    instance_id: str,
    guild_id: Optional[str],
    guild_name: Optional[str],
) -> DiscordBotStatus:
    """The bot is running. Refused (OtherInstance) while another bot,
    started earlier, still reports: a second bot would post everything
    twice."""
    row = db.get(DiscordBotStatus, 1)
    if row is None:
        row = DiscordBotStatus(status_id=1)
        db.add(row)
    alive = row.last_seen_at and utcnow() - row.last_seen_at < crud_discord.BOT_TIMEOUT
    if alive and row.instance_id and row.instance_id != instance_id:
        raise OtherInstance()
    row.instance_id = instance_id
    row.guild_id = guild_id
    row.guild_name = guild_name[:100] if guild_name else None
    row.last_seen_at = utcnow()
    purge_sent(db)
    return row


def stopped(db: Session, instance_id: str) -> None:
    """The bot stops: another one may start at once."""
    row = db.get(DiscordBotStatus, 1)
    if row is not None and row.instance_id == instance_id:
        row.instance_id = None
        row.last_seen_at = None


def site_status_channel(db: Session) -> Optional[str]:
    """Where the bot says the site stopped answering (and answers again)."""
    return crud_discord.feed_channel(db, DiscordFeed.SITE_STATUS)


# The outbox


def retry_delay(attempts: int) -> timedelta:
    """How long to wait after the `attempts`-th failure."""
    return min(FIRST_DELAY * (2 ** max(attempts - 1, 0)), LONGEST_DELAY)


def due_messages(db: Session, limit: int = BATCH) -> list[dict[str, Any]]:
    """The messages waiting whose time has come, oldest first, with the
    current emblem of their faction (it may have changed since)."""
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
    faction_ids = {
        int(row.payload["faction"]["faction_id"])
        for row in rows
        if isinstance(row.payload.get("faction"), dict)
        and row.payload["faction"].get("faction_id") is not None
    }
    emblems = (
        dict(
            db.query(Faction.faction_id, Faction.emblem_token)
            .filter(
                Faction.faction_id.in_(faction_ids), Faction.emblem_token.isnot(None)
            )
            .all()
        )
        if faction_ids
        else {}
    )
    messages = []
    for row in rows:
        faction = row.payload.get("faction") or {}
        messages.append(
            {
                "outbox_id": row.outbox_id,
                "channel_id": row.channel_id,
                "feed": row.feed,
                "payload": dict(row.payload),
                "attempts": row.attempts,
                "emblem_token": (
                    emblems.get(int(faction["faction_id"]))
                    if faction.get("faction_id") is not None
                    else None
                ),
            }
        )
    return messages


def mark_sent(db: Session, outbox_id: int) -> None:
    row = db.get(DiscordOutbox, outbox_id)
    if row is None:
        return
    row.status = OutboxStatus.SENT.value
    row.sent_at = utcnow()
    row.attempts += 1
    row.last_error = None


def mark_failed(db: Session, outbox_id: int, error: str, permanent: bool) -> str:
    """Count a failure; give up after MAX_ATTEMPTS, or at once when trying
    again cannot help (the channel is gone, the bot may not post there).
    Returns the new status."""
    row = db.get(DiscordOutbox, outbox_id)
    if row is None:
        return OutboxStatus.FAILED.value
    row.attempts += 1
    row.last_error = error[:300]
    if permanent or row.attempts >= MAX_ATTEMPTS:
        row.status = OutboxStatus.FAILED.value
    else:
        row.next_attempt_at = utcnow() + retry_delay(row.attempts)
    return row.status


def purge_sent(db: Session) -> int:
    return (
        db.query(DiscordOutbox)
        .filter(
            DiscordOutbox.status == OutboxStatus.SENT.value,
            DiscordOutbox.sent_at < utcnow() - KEEP_SENT,
        )
        .delete(synchronize_session=False)
    )


# The channels the bot sees


@dataclass(frozen=True)
class SeenChannel:
    channel_id: str
    name: str
    category: Optional[str]
    position: int
    can_post: bool
    kind: str = "text"  # or "forum"


def sync_channels(db: Session, channels: Iterable[SeenChannel]) -> None:
    """Replace the list of channels the discord admins choose from."""
    seen = {c.channel_id: c for c in channels}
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


# Forum posts (one per schematic)


def thread_of(db: Session, key: str, channel_id: str) -> Optional[str]:
    """The forum post already opened for `key` in this forum, if any."""
    row = db.get(DiscordThread, key)
    if row is None or row.channel_id != channel_id:
        return None
    return row.thread_id


def save_thread(db: Session, key: str, channel_id: str, thread_id: str) -> None:
    row = db.get(DiscordThread, key)
    if row is None:
        row = DiscordThread(thread_key=key)
        db.add(row)
    row.channel_id = channel_id
    row.thread_id = thread_id
    row.created_at = utcnow()


# The network board

BOARD = DiscordFeed.NETWORK_BOARD.value
BOARD_TEXT_MAX = 4000  # Discord: 4096 in a description
NOTICE_MAX = 120

ICONS = {"NORMAL": "🟢", "DISRUPTED": "🟠", "WORKS": "🟡", "CLOSED": "🔴"}
LABELS = {
    "NORMAL": "Normal",
    "DISRUPTED": "Perturbé",
    "WORKS": "Travaux",
    "CLOSED": "Fermé",
}
# From best to worst: a line shows its worst notice, the board its worst line
ORDER = ["NORMAL", "WORKS", "DISRUPTED", "CLOSED"]


def _epoch(moment: datetime) -> int:
    return int(moment.replace(tzinfo=timezone.utc).timestamp())


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= NOTICE_MAX else text[: NOTICE_MAX - 1] + "…"


def board_content(db: Session) -> dict[str, Any]:
    """What the board shows: title, text, state, and the next changes."""
    lines = db.query(Line).order_by(Line.code).all()
    rows, upcoming, worst = [], [], "NORMAL"
    for line in lines:
        notices = crud_notice.list_notices(db, line)
        active = [n for n in notices if n.active]
        state = max((n.status.value for n in active), key=ORDER.index, default="NORMAL")
        worst = max(worst, state, key=ORDER.index)
        name = f" · {line.name}" if line.name else ""
        row = f"{ICONS[state]} **{line.code}**{name} : {LABELS[state]}"
        for notice in active:
            until = (
                f" (jusqu'à <t:{_epoch(notice.ends_at)}:f>)" if notice.ends_at else ""
            )
            row += f"\n  ↳ {_short(notice.message)}{until}"
        rows.append(row)
        for notice in notices:
            if not notice.active:
                upcoming.append(
                    (
                        notice.starts_at,
                        f"{ICONS[notice.status.value]} {line.code} : "
                        f"{LABELS[notice.status.value]} à partir du "
                        f"<t:{_epoch(notice.starts_at)}:f>",
                    )
                )
    if not rows:
        text = "Aucune ligne sur le site."
    else:
        text, shown = "", 0
        for row in rows:
            if len(text) + len(row) + 40 > BOARD_TEXT_MAX:
                break
            text += ("\n" if text else "") + row
            shown += 1
        if shown < len(rows):
            text += f"\n… et {len(rows) - shown} autre(s) ligne(s) sur le site."
    later = [label for _, label in sorted(upcoming)[:5]]
    return {
        "title": "🚆 État du réseau",
        "text": text,
        "state": worst,
        "later": later,
    }


def content_hash(content: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def board_target(db: Session) -> dict[str, Any]:
    """Where the board goes, where it is now, and what it must show."""
    feed = db.get(DiscordFeedChannel, BOARD)
    live = db.get(DiscordLiveMessage, BOARD)
    on = bool(feed is not None and feed.enabled and feed.channel_id)
    content = board_content(db) if on else {}
    return {
        "channel_id": feed.channel_id if on else None,
        "message_id": live.message_id if live else None,
        "posted_in": live.channel_id if live else None,
        "content_hash": live.content_hash if live else None,
        "content": content,
        "new_hash": content_hash(content) if on else None,
    }


def save_board(db: Session, channel_id: str, message_id: str, digest: str) -> None:
    live = db.get(DiscordLiveMessage, BOARD)
    if live is None:
        live = DiscordLiveMessage(name=BOARD)
        db.add(live)
    live.channel_id = channel_id
    live.message_id = message_id
    live.content_hash = digest


def forget_board(db: Session) -> None:
    db.query(DiscordLiveMessage).filter(DiscordLiveMessage.name == BOARD).delete()


# Discord events (one per event of the site still to come)

NAME_MAX = 100
LOCATION_MAX = 100
DESCRIPTION_MAX = 1000


def _aware(moment: datetime) -> datetime:
    return moment.replace(tzinfo=timezone.utc)


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def event_fields(event: ServerEvent, site_url: str) -> dict[str, Any]:
    """What the Discord event shows."""
    place = crud_discord.event_place(event) or "Cube Crusader"
    organiser = (
        f"Organisé par {event.faction.name}"
        if event.faction
        else "Événement du serveur"
    )
    link = f"{site_url}/evenements#evenement-{event.event_id}"
    text = f"{organiser}. {event.description or ''}".strip()
    return {
        "name": _cut(event.title, NAME_MAX),
        "start_time": _aware(event.starts_at).isoformat(),
        "end_time": _aware(event.ends_at).isoformat(),
        "location": _cut(place, LOCATION_MAX),
        "description": _cut(text, DESCRIPTION_MAX - len(link) - 2) + "\n\n" + link,
    }


def _digest(fields: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(fields, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def event_changes(db: Session, site_url: str) -> list[dict[str, Any]]:
    """What Discord must be told, oldest event first: "fields" None means
    delete the Discord event (cancelled on the site)."""
    if crud_discord.feed_channel(db, DiscordFeed.EVENTS) is None:
        return []
    changes = []
    gone = db.query(ServerEvent).filter(
        ServerEvent.cancelled_at.isnot(None),
        ServerEvent.discord_event_id.isnot(None),
    )
    for event in gone:
        changes.append(
            {
                "event_id": event.event_id,
                "discord_event_id": event.discord_event_id,
                "fields": None,
                "digest": None,
            }
        )
    coming = db.query(ServerEvent).filter(
        ServerEvent.cancelled_at.is_(None), ServerEvent.starts_at > utcnow()
    )
    for event in coming.order_by(ServerEvent.starts_at):
        fields = event_fields(event, site_url)
        digest = _digest(fields)
        if digest != event.discord_hash:
            changes.append(
                {
                    "event_id": event.event_id,
                    "discord_event_id": event.discord_event_id,
                    "fields": fields,
                    "digest": digest,
                }
            )
    return changes


def save_event(
    db: Session,
    event_id: int,
    discord_event_id: Optional[str],
    digest: Optional[str],
) -> None:
    event = db.get(ServerEvent, event_id)
    if event is not None:
        event.discord_event_id = discord_event_id
        event.discord_hash = digest
