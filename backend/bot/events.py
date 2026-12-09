"""Events of the site on Discord: the reminder an hour before (a message
of the events channel), and a Discord event for each one coming, which the
members of the server can mark as interesting and get Discord's own
reminder for.

The Discord events follow the site: created, edited when the event changes,
deleted when it is cancelled. They need the "Manage Events" permission;
without it the channel messages still go out. Only events still to come
are created or changed (Discord refuses to move an event that started).
"""

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import aiohttp
import discord
from sqlalchemy.orm import Session

from app.crud import discord as crud_discord
from app.database import DiscordFeed, ServerEvent
from app.database.clock import utcnow

from .store import SessionFactory

log = logging.getLogger("aide.bot")

EVENTS_EVERY = 60  # seconds
NAME_MAX = 100
LOCATION_MAX = 100
DESCRIPTION_MAX = 1000


@dataclass
class EventChange:
    event_id: int
    discord_event_id: Optional[int]
    # None: delete the Discord event (cancelled on the site)
    fields: Optional[dict[str, Any]]
    digest: Optional[str]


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


def pending_changes(make_session: SessionFactory, site_url: str) -> list[EventChange]:
    """What Discord must be told, oldest event first."""
    now = utcnow()
    with make_session() as db:
        if crud_discord.feed_channel(db, DiscordFeed.EVENTS) is None:
            return []
        changes = []
        gone = db.query(ServerEvent).filter(
            ServerEvent.cancelled_at.isnot(None),
            ServerEvent.discord_event_id.isnot(None),
        )
        for event in gone:
            changes.append(
                EventChange(event.event_id, int(event.discord_event_id), None, None)
            )
        coming = db.query(ServerEvent).filter(
            ServerEvent.cancelled_at.is_(None), ServerEvent.starts_at > now
        )
        for event in coming.order_by(ServerEvent.starts_at):
            fields = event_fields(event, site_url)
            digest = _digest(fields)
            if digest != event.discord_hash:
                changes.append(
                    EventChange(
                        event.event_id,
                        int(event.discord_event_id) if event.discord_event_id else None,
                        fields,
                        digest,
                    )
                )
        return changes


def save_change(
    make_session: SessionFactory,
    event_id: int,
    discord_event_id: Optional[int],
    digest: Optional[str],
) -> None:
    with make_session() as db:
        event = db.get(ServerEvent, event_id)
        if event is not None:
            event.discord_event_id = str(discord_event_id) if discord_event_id else None
            event.discord_hash = digest
            db.commit()


def queue_reminders(make_session: SessionFactory) -> int:
    with make_session() as db:
        return crud_discord.queue_event_reminders(db)


class EventSync:
    def __init__(
        self,
        make_session: SessionFactory,
        site_url: str,
        get_guild: Callable[[], Optional[Any]],
    ) -> None:
        self.make_session = make_session
        self.site_url = site_url
        self.get_guild = get_guild
        self._warned = False

    async def refresh(self) -> dict[str, int]:
        """Reminders, then the Discord events; says how many of each."""
        done = {"reminded": 0, "created": 0, "edited": 0, "deleted": 0, "failed": 0}
        done["reminded"] = await asyncio.to_thread(queue_reminders, self.make_session)
        guild = self.get_guild()
        if guild is None:
            return done
        changes = await asyncio.to_thread(
            pending_changes, self.make_session, self.site_url
        )
        for change in changes:
            try:
                outcome, new_id = await self._apply(guild, change)
            except discord.Forbidden:
                if not self._warned:
                    log.warning(
                        "The bot may not manage the server's events: "
                        "give it the Manage Events permission"
                    )
                    self._warned = True
                done["failed"] += 1
                return done
            except (discord.HTTPException, aiohttp.ClientError, asyncio.TimeoutError):
                log.exception("A Discord event could not be updated")
                done["failed"] += 1
                continue
            await asyncio.to_thread(
                save_change, self.make_session, change.event_id, new_id, change.digest
            )
            done[outcome] += 1
        return done

    async def _apply(
        self, guild: Any, change: EventChange
    ) -> tuple[str, Optional[int]]:
        if change.fields is None:
            try:
                existing = await guild.fetch_scheduled_event(change.discord_event_id)
                await existing.delete()
            except discord.NotFound:
                pass  # deleted on Discord already
            return "deleted", None
        kwargs = {
            "name": change.fields["name"],
            "start_time": datetime.fromisoformat(change.fields["start_time"]),
            "end_time": datetime.fromisoformat(change.fields["end_time"]),
            "location": change.fields["location"],
            "description": change.fields["description"],
            "entity_type": discord.EntityType.external,
            "privacy_level": discord.PrivacyLevel.guild_only,
        }
        if change.discord_event_id is not None:
            try:
                existing = await guild.fetch_scheduled_event(change.discord_event_id)
                await existing.edit(**kwargs)
                return "edited", change.discord_event_id
            except discord.NotFound:
                pass  # deleted on Discord: created again
        created = await guild.create_scheduled_event(**kwargs)
        return "created", created.id
