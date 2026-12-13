"""What the site posts on Discord, and how the discord admins set it up.

Posting = adding a row to the outbox (models/discord.py), which the bot
empties. Like crud/notification.py, nothing here commits: a message belongs
to the transaction of the event it reports.

A payload holds what the bot needs to lay out the message, and nothing it
could not show to everybody in the channel: title, text, author, faction,
link (a path of the site, the bot adds its address) and a few fields.
"""

import urllib.parse
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core import settings
from ..database import (FACTION_ANNOUNCEMENTS, FORUM_FEEDS, Announcement,
                        ChannelKind, DiscordAccount, DiscordBotStatus,
                        DiscordFactionChannel, DiscordFeed, DiscordFeedChannel,
                        DiscordGuildChannel, DiscordOutbox, DiscordThread,
                        Faction, FactionEvent, Line, LineNotice, Offer,
                        OutboxStatus, Schematic, SchematicVersion, ServerEvent,
                        User)
from ..database.clock import utcnow
from ..misc import is_faction_announcer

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
    DiscordFeed.EVENTS: "Événements",
    DiscordFeed.SITE_STATUS: "Alertes : le site ne répond plus / de nouveau",
    DiscordFeed.STAFF_ALERTS: "Alertes de l'équipe : rôles et mots de passe",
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


def _posting_row(db: Session, faction_id: int) -> Optional[DiscordFactionChannel]:
    """The Discord settings of a faction, or None while it waits for the
    staff's approval: an unapproved faction posts nothing on Discord."""
    faction = db.get(Faction, faction_id)
    if faction is None or not faction.is_approved:
        return None
    return db.get(DiscordFactionChannel, faction_id)


def faction_channel(db: Session, faction_id: int) -> Optional[str]:
    """The channel of a faction's announcements, or None when it is off."""
    row = _posting_row(db, faction_id)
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


def staff_alert(
    db: Session, actor: User, title: str, text: str, path: str = "/admin"
) -> Optional[DiscordOutbox]:
    """A sensitive change made by the staff (a role, a password), for the
    team's channel. Next to the audit trail, so that the team sees it at once."""
    return enqueue(
        db,
        DiscordFeed.STAFF_ALERTS,
        {
            "type": "staff_alert",
            "title": _cut(title, TITLE_MAX),
            "text": _cut(text, TEXT_MAX),
            "path": path,
            "author": _author(db, actor),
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
            # Accepting from Discord: the bot asks who buys and how many,
            # then acts with the rights of the clicker's linked account
            "buttons": [
                {
                    "custom_id": f"aide:offer:{offer.offer_id}",
                    "label": "Accepter",
                    "style": "success",
                }
            ],
        },
    )


def schematic_thread_key(schematic: Schematic) -> str:
    return f"schematic:{schematic.schematic_id}"


def _schematic_thread(schematic: Schematic) -> dict[str, Any]:
    """The forum post of a schematic: opened by its first news, then reused
    (for a schematic published on Discord: its own post)."""
    return {
        "key": schematic_thread_key(schematic),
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
FACTION_JOURNAL = "faction_journal"
# Messages the discord admins never see in their failures list: private
# messages, and the activity feeds of the factions (for their members only)
PRIVATE_FEEDS = (DIRECT_MESSAGE, FACTION_JOURNAL)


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
        # A new channel is not posted to until the faction says so (and its
        # members say again that it is private to them)
        row.enabled = False
        row.journal_groups = []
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
            DiscordOutbox.feed.notin_(PRIVATE_FEEDS),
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
            DiscordOutbox.feed.notin_(PRIVATE_FEEDS),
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
        or message.feed in PRIVATE_FEEDS
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No failed message here"
        )
    message.status = OutboxStatus.PENDING.value
    message.attempts = 0
    message.next_attempt_at = utcnow()
    message.last_error = None
    return message


# The faction's activity feed on its channel

# Groups a faction switches on one by one; join requests are not among them
# (only the members who handle members see those)
JOURNAL_GROUPS: dict[str, tuple[str, frozenset[str]]] = {
    "members": (
        "Membres (arrivées, départs, rôles, direction)",
        frozenset(
            {
                "member_joined",
                "member_left",
                "member_kicked",
                "member_role_changed",
                "leadership_transferred",
            }
        ),
    ),
    "roles": (
        "Rôles (création, modification, suppression)",
        frozenset({"role_created", "role_updated", "role_deleted"}),
    ),
    "faction": (
        "Faction (nom, description, adhésions, approbation)",
        frozenset(
            {
                "faction_created",
                "faction_renamed",
                "faction_description_changed",
                "faction_admission_changed",
                "faction_approved",
                "faction_unapproved",
            }
        ),
    ),
    "offers": (
        "Offres (publiées, modifiées, annulées, acceptées)",
        frozenset(
            {
                "offer_created",
                "offer_updated",
                "offer_cancelled",
                "offer_cancelled_by_admin",
                "offer_sold",
                "offer_bought",
            }
        ),
    ),
    "documents": (
        "Documents (créés, modifiés, supprimés, restaurés)",
        frozenset(
            {
                "document_created",
                "document_updated",
                "document_deleted",
                "document_restored",
            }
        ),
    ),
}


# Not a group of the activity feed: each pending join request, with the
# buttons to answer it. Switched on by a member who handles members.
JOIN_REQUESTS_GROUP = "join_requests"
JOIN_REQUESTS_LABEL = (
    "Demandes d'adhésion, avec les boutons Accepter / Refuser "
    "(le message du joueur est visible de tout le salon)"
)
CHANNEL_GROUPS = (*JOURNAL_GROUPS, JOIN_REQUESTS_GROUP)


def journal_choices() -> list[tuple[str, str]]:
    return [(g, label) for g, (label, _) in JOURNAL_GROUPS.items()] + [
        (JOIN_REQUESTS_GROUP, JOIN_REQUESTS_LABEL)
    ]


def journal_group_of(kind: str) -> Optional[str]:
    for group, (_, kinds) in JOURNAL_GROUPS.items():
        if kind in kinds:
            return group
    return None


def describe_event(event: FactionEvent) -> str:
    """What an event says, as a sentence (as utils/factionevents.ts does)."""
    actor = event.actor_name or "Quelqu'un"
    target = event.target_name or "?"
    detail = event.detail or ""
    phrases = {
        "member_joined": (
            f"{target} a rejoint la faction (demande acceptée par {actor})"
            if event.actor_name
            else f"{target} a rejoint la faction"
        ),
        "member_left": f"{actor} a quitté la faction",
        "member_kicked": f"{actor} a exclu {target}",
        "member_role_changed": f"{actor} a donné le rôle « {detail} » à {target}",
        "leadership_transferred": (
            f"{actor} a transmis la direction de la faction à {target}"
        ),
        "role_created": f"{actor} a créé le rôle « {target} »",
        "role_updated": (
            f"{actor} a modifié le rôle « {target} » (anciennement « {detail} »)"
            if detail
            else f"{actor} a modifié le rôle « {target} »"
        ),
        "role_deleted": f"{actor} a supprimé le rôle « {target} »",
        "faction_created": f"{actor} a fondé la faction",
        "faction_renamed": f"{actor} a renommé la faction « {detail} » en « {target} »",
        "faction_description_changed": (
            f"{actor} a modifié la description de la faction"
        ),
        "faction_admission_changed": (
            f"{actor} a soumis les adhésions à validation"
            if detail == "on_request"
            else f"{actor} a ouvert la faction à tous"
        ),
        "faction_approved": "L'administration a approuvé la faction",
        "faction_unapproved": "L'administration a retiré l'approbation de la faction",
        "offer_created": f"{actor} a publié l'offre « {target} » ({detail})",
        "offer_updated": f"{actor} a modifié l'offre « {target} »",
        "offer_cancelled": f"{actor} a annulé l'offre « {target} »",
        "offer_cancelled_by_admin": (
            f"Un administrateur a annulé l'offre « {target} » : {detail}"
        ),
        "offer_sold": (
            f"{actor} a accepté l'offre « {target} » de la faction ({detail})"
        ),
        "offer_bought": (
            f"{actor} a accepté l'offre « {target} » au nom de la faction ({detail})"
        ),
        "document_created": f"{actor} a créé le document « {target} »",
        "document_updated": f"{actor} a modifié le document « {target} »",
        "document_deleted": f"{actor} a supprimé le document « {target} »",
        "document_restored": (
            f"{actor} a restauré la version {detail} du document « {target} »"
            if detail
            else f"{actor} a restauré le document supprimé « {target} »"
        ),
    }
    return phrases.get(event.kind, event.kind)


def faction_event_recorded(db: Session, event: FactionEvent) -> Optional[DiscordOutbox]:
    """Post an event of a faction's activity feed on its channel, if the
    faction switched its group on there."""
    if event.restricted:
        return None
    group = journal_group_of(event.kind)
    row = _posting_row(db, event.faction_id)
    if (
        group is None
        or row is None
        or not row.channel_id
        or group not in (row.journal_groups or [])
    ):
        return None
    faction = db.get(Faction, event.faction_id)
    return _queue(
        db,
        FACTION_JOURNAL,
        row.channel_id,
        {
            "type": "faction_event",
            "title": "Journal de la faction",
            "text": _cut(describe_event(event), TEXT_MAX),
            "path": f"/faction/{event.faction_id}",
            "faction": _faction(faction),
        },
    )


def set_faction_journal(
    db: Session,
    faction: Faction,
    groups: list[str],
    private: bool,
    user: User,
) -> DiscordFactionChannel:
    """Choose the groups of the activity feed posted on the faction's channel.

    Switching one on is for a member of the faction who writes its
    announcements, who says the channel is private to the faction (the bot
    cannot check who reads it). Anybody allowed here may switch them off."""
    row = db.get(DiscordFactionChannel, faction.faction_id)
    if row is None or not row.channel_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This faction has no Discord channel",
        )
    unknown = set(groups) - set(CHANNEL_GROUPS)
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown group: {sorted(unknown)[0]}",
        )
    adding = set(groups) - set(row.journal_groups or [])
    if adding:
        if not is_faction_announcer(user, faction.faction_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only a member of the faction may post its activity feed",
            )
        if JOIN_REQUESTS_GROUP in adding:
            from ..misc import FactionPermission, check_faction_permission

            check_faction_permission(
                user,
                FactionPermission.HANDLE_MEMBERS,
                target_faction_id=faction.faction_id,
            )
        if not private:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Confirm that only the faction's members can read the channel",
            )
    row.journal_groups = [g for g in CHANNEL_GROUPS if g in groups]
    row.updated_at = utcnow()
    row.updated_by_user_id = user.user_id
    return row


def join_request_created(
    db: Session, request_id: int, faction: Faction, applicant: User, message: str
) -> Optional[DiscordOutbox]:
    """A new join request on the faction's channel, with the buttons to
    answer it (the bot checks the rights of whoever clicks)."""
    row = _posting_row(db, faction.faction_id)
    if (
        row is None
        or not row.channel_id
        or JOIN_REQUESTS_GROUP not in (row.journal_groups or [])
    ):
        return None
    return _queue(
        db,
        FACTION_JOURNAL,
        row.channel_id,
        {
            "type": "join_request",
            "title": "Demande d'adhésion",
            "text": _cut(
                f"{applicant.username} demande à rejoindre la faction."
                + (f"\n\n> {message}" if message else ""),
                TEXT_MAX,
            ),
            "path": f"/faction/{faction.faction_id}",
            "faction": _faction(faction),
            "buttons": [
                {
                    "custom_id": f"aide:join:{request_id}:accept",
                    "label": "Accepter",
                    "style": "success",
                },
                {
                    "custom_id": f"aide:join:{request_id}:refuse",
                    "label": "Refuser",
                    "style": "danger",
                },
            ],
        },
    )


# Events

EVENT_REMINDER = timedelta(hours=1)
DIMENSION_NAMES = {"overworld": "Overworld", "nether": "Nether", "end": "End"}


def event_place(event: ServerEvent, site_url: str = "") -> Optional[str]:
    """Where, in words, with a link to the map when it has coordinates."""
    name = _cut(event.place, 100) if event.place else None
    if event.x is None or event.z is None:
        return name
    dimension = event.dimension or "overworld"
    query = urllib.parse.urlencode(
        {
            "dim": dimension,
            "x": event.x,
            "z": event.z,
            "zoom": 4,
            "nom": (event.place or event.title)[:60],
        }
    )
    where = f"{DIMENSION_NAMES.get(dimension, dimension)} {event.x} / {event.z}"
    label = f"{name} ({where})" if name else where
    return f"[{label}]({site_url}/actual?{query})" if site_url else label


def _event_payload(db: Session, event: ServerEvent, kind: str) -> dict[str, Any]:
    fields = []
    place = event_place(event)
    if place:
        fields.append({"name": "Lieu", "value": place})
    return {
        "type": kind,
        "title": _cut(event.title, TITLE_MAX),
        "text": _cut(event.description or "", TEXT_MAX),
        "path": f"/evenements#evenement-{event.event_id}",
        "author": _author(db, event.author),
        "faction": _faction(event.faction),
        "fields": fields,
        "starts_at": _iso(event.starts_at),
        "ends_at": _iso(event.ends_at),
        # Coordinates for the map link of the embed (the bot adds the site)
        "map": (
            {"dim": event.dimension or "overworld", "x": event.x, "z": event.z}
            if event.x is not None and event.z is not None
            else None
        ),
    }


def event_published(
    db: Session, event: ServerEvent, author: Optional[User]
) -> Optional[DiscordOutbox]:
    return enqueue(db, DiscordFeed.EVENTS, _event_payload(db, event, "event"))


def event_cancelled(db: Session, event: ServerEvent) -> Optional[DiscordOutbox]:
    payload = _event_payload(db, event, "event_cancelled")
    payload["title"] = _cut(f"Annulé : {event.title}", TITLE_MAX)
    payload["text"] = ""
    return enqueue(db, DiscordFeed.EVENTS, payload)


def queue_event_reminders(db: Session) -> int:
    """Remind the events channel of the events starting within the hour
    (the bot calls this; it commits). Returns how many were queued."""
    if feed_channel(db, DiscordFeed.EVENTS) is None:
        return 0
    now = utcnow()
    due = (
        db.query(ServerEvent)
        .filter(
            ServerEvent.cancelled_at.is_(None),
            ServerEvent.reminded_at.is_(None),
            ServerEvent.starts_at > now,
            ServerEvent.starts_at <= now + EVENT_REMINDER,
        )
        .all()
    )
    for event in due:
        payload = _event_payload(db, event, "event_reminder")
        payload["title"] = _cut(f"Bientôt : {event.title}", TITLE_MAX)
        enqueue(db, DiscordFeed.EVENTS, payload)
        event.reminded_at = now
    db.commit()
    return len(due)


def thread_url(db: Session, thread_key: str) -> Optional[str]:
    """The address of the forum post the bot opened for a thing
    ("schematic:12"), or None."""
    thread = db.get(DiscordThread, thread_key)
    if thread is None:
        return None
    guild_id = settings.DISCORD_GUILD_ID
    if not guild_id:
        row = db.get(DiscordBotStatus, 1)
        guild_id = row.guild_id if row is not None and row.guild_id else ""
    if not guild_id.isdigit() or not thread.thread_id.isdigit():
        return None
    return f"https://discord.com/channels/{guild_id}/{thread.thread_id}"
