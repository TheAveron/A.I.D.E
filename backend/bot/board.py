"""The network board: one message, in the channel chosen for it on the site,
that the bot edits whenever the state of a line changes (a notice opened,
closed, or reaching its start or end date).

The bot asks the site for the state every BOARD_EVERY seconds and edits the
message only when what it shows has changed. A deleted message is posted again; a board
moved to another channel is posted there (the old one is deleted, if Discord
still has it).
"""

import asyncio
import logging
from datetime import timezone
from typing import Any, Awaitable, Callable, Optional

import aiohttp
import discord

from app.database.clock import utcnow

from .api import Api
from .embeds import FOOTER, GREEN, GREY, ORANGE, RED, YELLOW

log = logging.getLogger("aide.bot")

BOARD_EVERY = 30  # seconds

COLORS = {"NORMAL": GREEN, "WORKS": YELLOW, "DISRUPTED": ORANGE, "CLOSED": RED}


def build_board_embed(content: dict[str, Any], site_url: str) -> discord.Embed:
    embed = discord.Embed(
        title=content["title"],
        description=content["text"],
        url=f"{site_url}/lines",
        color=COLORS.get(content["state"], GREY),
        timestamp=utcnow().replace(tzinfo=timezone.utc),
    )
    if content["later"]:
        embed.add_field(name="À venir", value="\n".join(content["later"]))
    embed.set_footer(text=f"{FOOTER} · mis à jour")
    return embed


# Discord

ChannelLookup = Callable[[int], Awaitable[Optional[Any]]]


def _id(value: Optional[str]) -> Optional[int]:
    return int(value) if value else None


class Board:
    """The site says what the board must show (api: GET /internal/bot/board),
    the bot puts it on Discord and tells where it is."""

    def __init__(self, api: Api, site_url: str, find_channel: ChannelLookup) -> None:
        self.api = api
        self.site_url = site_url
        self.find_channel = find_channel

    async def refresh(self) -> str:
        """Bring the board up to date; says what it did (for the tests and
        the log): "off", "same", "edited", "posted", "removed", "failed"."""
        target = await self.api.call("GET", "/internal/bot/board")
        channel_id = _id(target["channel_id"])
        message_id = _id(target["message_id"])
        posted_in = _id(target["posted_in"])
        if channel_id is None:
            if message_id is None:
                return "off"
            # Switched off: the message goes (it would show an old state)
            await self._delete(posted_in, message_id)
            await self.api.call("DELETE", "/internal/bot/board")
            return "removed"
        digest = target["new_hash"]
        same_place = posted_in == channel_id
        if same_place and target["content_hash"] == digest:
            return "same"
        embed = build_board_embed(target["content"], self.site_url)
        quiet = discord.AllowedMentions.none()
        try:
            channel = await self.find_channel(channel_id)
            if channel is None:
                return "failed"
            if same_place and message_id is not None:
                try:
                    await channel.get_partial_message(message_id).edit(
                        embed=embed, allowed_mentions=quiet
                    )
                    await self._save(channel_id, message_id, digest)
                    return "edited"
                except discord.NotFound:
                    pass  # deleted on Discord: posted again below
            elif message_id is not None:
                await self._delete(posted_in, message_id)
            sent = await channel.send(embed=embed, allowed_mentions=quiet)
        except (discord.HTTPException, aiohttp.ClientError, asyncio.TimeoutError):
            log.exception("The network board could not be updated")
            return "failed"
        await self._save(channel_id, sent.id, digest)
        return "posted"

    async def _save(self, channel_id: int, message_id: int, digest: str) -> None:
        await self.api.call(
            "PUT",
            "/internal/bot/board",
            json={
                "channel_id": str(channel_id),
                "message_id": str(message_id),
                "content_hash": digest,
            },
        )

    async def _delete(self, channel_id: Optional[int], message_id: int) -> None:
        if channel_id is None:
            return
        try:
            channel = await self.find_channel(channel_id)
            if channel is not None:
                await channel.get_partial_message(message_id).delete()
        except (discord.HTTPException, aiohttp.ClientError, asyncio.TimeoutError):
            pass  # already gone, or not ours to delete any more
