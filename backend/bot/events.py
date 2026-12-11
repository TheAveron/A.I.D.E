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
import logging
from datetime import datetime
from typing import Any, Callable, Optional

import aiohttp
import discord

from .api import Api

log = logging.getLogger("aide.bot")

EVENTS_EVERY = 60  # seconds


class EventSync:
    """The site says what changed (api: GET /internal/bot/events), the bot
    tells Discord and reports the Discord event's id back."""

    def __init__(
        self,
        api: Api,
        get_guild: Callable[[], Optional[Any]],
    ) -> None:
        self.api = api
        self.get_guild = get_guild
        self._warned = False

    async def refresh(self) -> dict[str, int]:
        """Reminders, then the Discord events; says how many of each."""
        done = {"reminded": 0, "created": 0, "edited": 0, "deleted": 0, "failed": 0}
        reminded = await self.api.call("POST", "/internal/bot/events/reminders")
        done["reminded"] = int(reminded["reminded"])
        guild = self.get_guild()
        if guild is None:
            return done
        changes = await self.api.call("GET", "/internal/bot/events")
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
            await self.api.call(
                "PUT",
                f"/internal/bot/events/{int(change['event_id'])}",
                json={
                    "discord_event_id": str(new_id) if new_id else None,
                    "digest": change["digest"],
                },
            )
            done[outcome] += 1
        return done

    async def _apply(
        self, guild: Any, change: dict[str, Any]
    ) -> tuple[str, Optional[int]]:
        discord_id = (
            int(change["discord_event_id"]) if change["discord_event_id"] else None
        )
        fields = change["fields"]
        if fields is None:
            try:
                existing = await guild.fetch_scheduled_event(discord_id)
                await existing.delete()
            except discord.NotFound:
                pass  # deleted on Discord already
            return "deleted", None
        kwargs = {
            "name": fields["name"],
            "start_time": datetime.fromisoformat(fields["start_time"]),
            "end_time": datetime.fromisoformat(fields["end_time"]),
            "location": fields["location"],
            "description": fields["description"],
            "entity_type": discord.EntityType.external,
            "privacy_level": discord.PrivacyLevel.guild_only,
        }
        if discord_id is not None:
            try:
                existing = await guild.fetch_scheduled_event(discord_id)
                await existing.edit(**kwargs)
                return "edited", discord_id
            except discord.NotFound:
                pass  # deleted on Discord: created again
        created = await guild.create_scheduled_event(**kwargs)
        return "created", created.id
