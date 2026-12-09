"""What the site posts on Discord, and how the discord admins set it up.

Posting = adding a row to the outbox (models/discord.py), which the bot
empties. Like crud/notification.py, nothing here commits: a message belongs
to the transaction of the event it reports.

A payload holds what the bot needs to lay out the message, and nothing it
could not show to everybody in the channel: title, text, author, faction,
link (a path of the site, the bot adds its address) and a few fields.
"""

from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import (FACTION_ANNOUNCEMENTS, FORUM_FEEDS, Announcement,
                        ChannelKind, DiscordAccount, DiscordBotStatus,
                        DiscordFactionChannel, DiscordFeed, DiscordFeedChannel,
                        DiscordGuildChannel, DiscordOutbox, Faction, Line,
                        LineNotice, Offer, OutboxStatus, Schematic,
                        SchematicVersion, User)
from ..database.clock import utcnow

# Discord allows 4096 characters in the text of an embed: long announcements
# are cut, the link leads to the whole text
TEXT_MAX = 1500
TITLE_MAX = 250

# The bot writes its status every minute or so: past this, it is stopped
BOT_TIMEOUT = timedelta(minutes=3)

FEED_LABELS = {
    DiscordFeed.SERVER_ANNOUNCEMENTS: "Annonces du serveur",
    DiscordFeed.LINE_NOTICES: "Perturbations des lignes",
    DiscordFeed.PUBLIC_OFFERS: "Offres publiques du marché",
    DiscordFeed.SCHEMATICS: "Schematics (salon forum)",
    DiscordFeed.NETWORK_BOARD: "Tableau d'état du réseau",
}

_STATUS_LABELS = {
    "NORMAL": "Normal",
    "DISRUPTED": "Perturbé",
    "WORKS": "Travaux",
    "CLOSED": "Fermé",
}


def _cut(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _iso(moment: Optional[datetime]) -> Optional[str]:
    return moment.isoformat() if moment else None


def _author(db: Session, user: Optional[User]) -> Optional[dict[str, Any]]:
    """Who wrote it: messages are signed with the site account, and with the
    Discord account linked to it, if any (shown as a mention, which pings
    nobody: the bot posts with mentions off)."""
    if user is None:
        return None
    author: dict[str, Any] = {"user_id": user.user_id, "username": user.username}
    link = db.get(DiscordAccount, user.user_id)
    if link is not None:
        author["discord_id"] = link.discord_id
    return author


def _faction(faction: Optional[Faction]) -> Optional[dict[str, Any]]:
    if faction is None:
        return None
    return {
        "faction_id": faction.faction_id,
        "name": faction.name,
        "color": faction.color,
        # The emblem's address changes with it (no stale image in Discord's
        # cache): /factions/emblem/{id}?v={token}
        "emblem_token": faction.emblem_token,
    }


def feed_channel(db: Session, feed: DiscordFeed) -> Optional[str]:
    """The channel `feed` goes to, or None when it is switched off."""
    row = db.get(DiscordFeedChannel, feed.value)
    if row is None or not row.enabled or not row.channel_id:
        return None
    return row.channel_id


def faction_channel(db: Session, faction_id: int) -> Optional[str]:
    """The channel of a faction's announcements, or None when it is off."""
    row = db.get(DiscordFactionChannel, faction_id)
    if row is None or not row.enabled or not row.channel_id:
        return None
    return row.channel_id


# Set by the bot while it runs a slash command: what is published then says
# it came from Discord
published_via: ContextVar[Optional[str]] = ContextVar(
    "discord_published_via", default=None
)


def _queue(
    db: Session, feed: str, channel_id: str, payload: dict[str, Any]
) -> DiscordOutbox:
    via = published_via.get()
    if via:
        payload = {**payload, "via": via}
    message = DiscordOutbox(
        feed=feed,
        channel_id=channel_id,
        payload={"feed": feed, **payload},
        status=OutboxStatus.PENDING.value,
        attempts=0,
        next_attempt_at=utcnow(),
    )
    db.add(message)
    return message


def enqueue(
    db: Session, feed: DiscordFeed, payload: dict[str, Any]
) -> Optional[DiscordOutbox]:
    """Post `payload` on the channel of `feed`, if it has one.

    A feed switched off posts nothing, and nothing waits for it: switching
    it on later does not flood the channel with the past.
    """
    channel_id = feed_channel(db, feed)
    if channel_id is None:
        return None
    return _queue(db, feed.value, channel_id, payload)


# What the site posts


def announcement_published(
    db: Session, announcement: Announcement, author: User
) -> Optional[DiscordOutbox]:
    """A server announcement, or a faction's on the faction's own channel."""
    if announcement.faction_id is not None:
        channel_id = faction_channel(db, announcement.faction_id)
        if channel_id is None:
            return None
        faction = db.get(Faction, announcement.faction_id)
        return _queue(
            db,
            FACTION_ANNOUNCEMENTS,
            channel_id,
            {
                "type": "faction_announcement",
                "title": _cut(announcement.title, TITLE_MAX),
                "text": _cut(announcement.content, TEXT_MAX),
                "path": f"/faction/{announcement.faction_id}",
                "author": _author(db, author),
                "faction": _faction(faction),
                "ends_at": _iso(announcement.ends_at),
            },
        )
    return enqueue(
        db,
        DiscordFeed.SERVER_ANNOUNCEMENTS,
        {
            "type": "announcement",
            "title": _cut(announcement.title, TITLE_MAX),
            "text": _cut(announcement.content, TEXT_MAX),
            "path": "/",
            "author": _author(db, author),
            "ends_at": _iso(announcement.ends_at),
        },
    )


def _line_title(line: Line) -> str:
    return f"Ligne {line.code}" + (f" · {line.name}" if line.name else "")


def line_notice_published(
    db: Session, line: Line, notice: LineNotice, author: User
) -> Optional[DiscordOutbox]:
    return enqueue(
        db,
        DiscordFeed.LINE_NOTICES,
        {
            "type": "line_notice",
            "title": _cut(_line_title(line), TITLE_MAX),
            "text": _cut(notice.message, TEXT_MAX),
            "path": f"/line/{line.code}",
            "author": _author(db, author),
            "status": notice.status,
            "fields": [
                {"name": "État", "value": _STATUS_LABELS.get(notice.status, "")},
            ],
            "line_color": line.color,
            "starts_at": _iso(notice.starts_at),
            "ends_at": _iso(notice.ends_at),
        },
    )


def line_notice_closed(
    db: Session, line: Line, notice: LineNotice, author: User
) -> Optional[DiscordOutbox]:
    return enqueue(
        db,
        DiscordFeed.LINE_NOTICES,
        {
            "type": "line_notice_closed",
            "title": _cut(_line_title(line), TITLE_MAX),
            "text": "Fin de l'avis : « " + _cut(notice.message, TEXT_MAX - 40) + " »",
            "path": f"/line/{line.code}",
            "author": _author(db, author),
            "status": "NORMAL",
            "line_color": line.color,
        },
    )


def offer_published(
    db: Session, offer: Offer, author: Optional[User]
) -> Optional[DiscordOutbox]:
    """A new offer, unless it is private (only its addressees may see it)."""
    if offer.is_private:
        return None
    selling = offer.offer_type.value == "SELL"
    return enqueue(
        db,
        DiscordFeed.PUBLIC_OFFERS,
        {
            "type": "offer",
            "title": _cut(
                ("Vente : " if selling else "Achat : ") + offer.item_description,
                TITLE_MAX,
            ),
            "text": "",
            "path": "/offers",
            "author": _author(db, author or offer.user),
            "faction": _faction(offer.faction),
            "offer_type": offer.offer_type.value,
            "fields": [
                {"name": "Quantité", "value": str(offer.quantity)},
                {
                    "name": "Prix unitaire",
                    "value": f"{offer.price_per_unit:g} {offer.currency_name}",
                },
            ],
            "expires_at": _iso(offer.expires_at),
        },
    )


def _schematic_thread(schematic: Schematic) -> dict[str, Any]:
    """The forum post of a schematic: opened by its first news, then reused."""
    return {
        "key": f"schematic:{schematic.schematic_id}",
        "name": _cut(schematic.title, 100),
    }


def _size(version: SchematicVersion) -> str:
    return f"{version.size_x} × {version.size_y} × {version.size_z}"


def schematic_published(
    db: Session, schematic: Schematic, author: User
) -> Optional[DiscordOutbox]:
    """A new schematic: a new post in the forum (the caller flushed it)."""
    version = schematic.versions[0] if schematic.versions else None
    tags = ", ".join(sorted(t.tag for t in schematic.tags))
    fields = []
    if version is not None:
        fields += [
            {"name": "Taille", "value": _size(version)},
            {"name": "Blocs", "value": str(version.block_count)},
        ]
    if tags:
        fields.append({"name": "Étiquettes", "value": tags})
    return enqueue(
        db,
        DiscordFeed.SCHEMATICS,
        {
            "type": "schematic",
            "title": _cut(schematic.title, TITLE_MAX),
            "text": _cut(schematic.description or "", TEXT_MAX),
            "path": f"/schematique/{schematic.schematic_id}",
            "author": _author(db, author),
            "fields": fields,
            "thread": _schematic_thread(schematic),
        },
    )


def schematic_version_added(
    db: Session, schematic: Schematic, version: SchematicVersion, author: User
) -> Optional[DiscordOutbox]:
    return enqueue(
        db,
        DiscordFeed.SCHEMATICS,
        {
            "type": "schematic_version",
            "title": _cut(f"Version {version.number} : {schematic.title}", TITLE_MAX),
            "text": _cut(version.comment or "", TEXT_MAX),
            "path": f"/schematique/{schematic.schematic_id}",
            "author": _author(db, author),
            "fields": [
                {"name": "Taille", "value": _size(version)},
                {"name": "Blocs", "value": str(version.block_count)},
            ],
            "thread": _schematic_thread(schematic),
        },
    )


def schematic_compliant(
    db: Session, schematic: Schematic, version: SchematicVersion, reviewer: User
) -> Optional[DiscordOutbox]:
    """The "conforme aux normes ferroviaires" badge given to a version."""
    return enqueue(
        db,
        DiscordFeed.SCHEMATICS,
        {
            "type": "schematic_compliant",
            "title": _cut(
                f"✅ Conforme aux normes ferroviaires : {schematic.title} "
                f"(version {version.number})",
                TITLE_MAX,
            ),
            "text": "",
            "path": f"/schematique/{schematic.schematic_id}",
            "author": _author(db, reviewer),
            "thread": _schematic_thread(schematic),
        },
    )


# The outbox "feed" of private messages: channel_id holds the Discord id of
# the person, not a channel's
DIRECT_MESSAGE = "direct_message"


def direct_message(
    db: Session, user_id: int, title: str, text: str, link: Optional[str]
) -> Optional[DiscordOutbox]:
    """A notification sent privately by the bot, if the account is linked."""
    account = db.get(DiscordAccount, user_id)
    if account is None:
        return None
    return _queue(
        db,
        DIRECT_MESSAGE,
        account.discord_id,
        {
            "type": "notification",
            "title": _cut(title, TITLE_MAX),
            "text": _cut(text, TEXT_MAX),
            "path": link or "/notifications",
        },
    )


def _check_no_test_waiting(db: Session, channel_id: str) -> None:
    """One test message at a time in a channel: the button is not a way to
    flood it while the bot is stopped."""
    waiting = (
        db.query(DiscordOutbox.outbox_id)
        .filter(
            DiscordOutbox.channel_id == channel_id,
            DiscordOutbox.status == OutboxStatus.PENDING.value,
            DiscordOutbox.payload["type"].as_string() == "test",
        )
        .first()
    )
    if waiting is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A test message is already waiting for the bot",
        )


def post_test_message(db: Session, feed: DiscordFeed, author: User) -> DiscordOutbox:
    """The "send a test message" button: posted even if the feed is off."""
    row = db.get(DiscordFeedChannel, feed.value)
    if row is None or not row.channel_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Choose a channel for this feed first",
        )
    _check_no_test_waiting(db, row.channel_id)
    return _queue(
        db,
        feed.value,
        row.channel_id,
        {
            "type": "test",
            "title": "Message de test",
            "text": f"Ce salon reçoit : {FEED_LABELS[feed]}.",
            "path": "/",
            "author": _author(db, author),
            # In a forum: a post of its own, never one of a schematic
            **(
                {"thread": {"key": None, "name": "Message de test"}}
                if feed in FORUM_FEEDS
                else {}
            ),
        },
    )


def post_faction_test_message(
    db: Session, faction: Faction, author: User
) -> DiscordOutbox:
    row = db.get(DiscordFactionChannel, faction.faction_id)
    if row is None or not row.channel_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This faction has no Discord channel",
        )
    _check_no_test_waiting(db, row.channel_id)
    return _queue(
        db,
        FACTION_ANNOUNCEMENTS,
        row.channel_id,
        {
            "type": "test",
            "title": "Message de test",
            "text": f"Ce salon reçoit les annonces de {faction.name}.",
            "path": f"/faction/{faction.faction_id}",
            "author": _author(db, author),
            "faction": _faction(faction),
        },
    )


# Setting it up


def guild_channels(db: Session) -> list[DiscordGuildChannel]:
    return (
        db.query(DiscordGuildChannel)
        .order_by(
            DiscordGuildChannel.category.asc().nulls_first(),
            DiscordGuildChannel.position,
            DiscordGuildChannel.name,
        )
        .all()
    )


def _check_postable(
    db: Session, channel_id: str, kind: ChannelKind = ChannelKind.TEXT
) -> DiscordGuildChannel:
    channel = db.get(DiscordGuildChannel, channel_id)
    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unknown channel: the bot has not seen it on the server",
        )
    if not channel.can_post:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The bot is not allowed to post in this channel",
        )
    if channel.kind != kind.value:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "This feed needs a forum channel"
                if kind is ChannelKind.FORUM
                else "This feed needs a text channel, not a forum"
            ),
        )
    return channel


def set_feed(
    db: Session,
    feed: DiscordFeed,
    channel_id: Optional[str],
    enabled: bool,
    admin: User,
) -> DiscordFeedChannel:
    """Point `feed` at a channel the bot has seen (and may post to)."""
    if channel_id is not None:
        kind = ChannelKind.FORUM if feed in FORUM_FEEDS else ChannelKind.TEXT
        _check_postable(db, channel_id, kind)
        taken = (
            db.query(DiscordFactionChannel.faction_id)
            .filter(DiscordFactionChannel.channel_id == channel_id)
            .first()
        )
        if taken is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This channel is a faction's announcement channel",
            )
    if enabled and channel_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A feed needs a channel to be switched on",
        )
    row = db.get(DiscordFeedChannel, feed.value)
    if row is None:
        row = DiscordFeedChannel(feed=feed.value)
        db.add(row)
    row.channel_id = channel_id
    row.enabled = enabled
    row.updated_at = utcnow()
    row.updated_by_user_id = admin.user_id
    return row


def set_faction_channel(
    db: Session, faction: Faction, channel_id: Optional[str], admin: User
) -> DiscordFactionChannel:
    """Give a faction its announcement channel (a discord admin), or take it
    back (None, which also switches posting off)."""
    if channel_id is not None:
        _check_postable(db, channel_id)
        other = (
            db.query(DiscordFactionChannel.faction_id)
            .filter(
                DiscordFactionChannel.channel_id == channel_id,
                DiscordFactionChannel.faction_id != faction.faction_id,
            )
            .first()
        )
        if other is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This channel already belongs to another faction",
            )
        feed = (
            db.query(DiscordFeedChannel.feed)
            .filter(DiscordFeedChannel.channel_id == channel_id)
            .first()
        )
        if feed is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This channel already receives a feed of the site",
            )
    row = db.get(DiscordFactionChannel, faction.faction_id)
    if row is None:
        row = DiscordFactionChannel(faction_id=faction.faction_id, enabled=False)
        db.add(row)
    if row.channel_id != channel_id:
        # A new channel is not posted to until the faction says so
        row.enabled = False
    row.channel_id = channel_id
    row.updated_at = utcnow()
    row.updated_by_user_id = admin.user_id
    return row


def set_faction_enabled(
    db: Session, faction: Faction, enabled: bool, user: User
) -> DiscordFactionChannel:
    """Post the faction's announcements on its channel, or stop."""
    row = db.get(DiscordFactionChannel, faction.faction_id)
    if row is None or not row.channel_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This faction has no Discord channel",
        )
    row.enabled = enabled
    row.updated_at = utcnow()
    row.updated_by_user_id = user.user_id
    return row


def bot_status(db: Session) -> tuple[Optional[DiscordBotStatus], bool]:
    """The bot's last report, and whether it is running."""
    row = db.get(DiscordBotStatus, 1)
    running = bool(
        row and row.last_seen_at and utcnow() - row.last_seen_at < BOT_TIMEOUT
    )
    return row, running


def outbox_counts(db: Session) -> dict[str, int]:
    rows = (
        db.query(DiscordOutbox.status, func.count(DiscordOutbox.outbox_id))
        .filter(
            DiscordOutbox.status != OutboxStatus.SENT.value,
            DiscordOutbox.feed != DIRECT_MESSAGE,
        )
        .group_by(DiscordOutbox.status)
        .all()
    )
    counts = {s.value: 0 for s in OutboxStatus if s is not OutboxStatus.SENT}
    counts.update({name: number for name, number in rows})
    return counts


def failures(db: Session, limit: int = 20) -> list[DiscordOutbox]:
    return (
        db.query(DiscordOutbox)
        .filter(
            DiscordOutbox.status == OutboxStatus.FAILED.value,
            # Private messages are nobody else's business (and a closed
            # inbox is the person's choice): not listed, not sent again
            DiscordOutbox.feed != DIRECT_MESSAGE,
        )
        .order_by(DiscordOutbox.outbox_id.desc())
        .limit(limit)
        .all()
    )


def retry(db: Session, outbox_id: int) -> DiscordOutbox:
    message = db.get(DiscordOutbox, outbox_id)
    if (
        message is None
        or message.status != OutboxStatus.FAILED.value
        or message.feed == DIRECT_MESSAGE
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No failed message here"
        )
    message.status = OutboxStatus.PENDING.value
    message.attempts = 0
    message.next_attempt_at = utcnow()
    message.last_error = None
    return message
