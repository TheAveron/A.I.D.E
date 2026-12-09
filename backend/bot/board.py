"""The network board: one message, in the channel chosen for it on the site,
that the bot edits whenever the state of a line changes (a notice opened,
closed, or reaching its start or end date).

The bot reads the state every BOARD_EVERY seconds and edits the message only
when what it shows has changed. A deleted message is posted again; a board
moved to another channel is posted there (the old one is deleted, if Discord
still has it).
"""

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Optional

import aiohttp
import discord
from sqlalchemy.orm import Session

from app.crud import line_notice as crud_notice
from app.database import (DiscordFeed, DiscordFeedChannel, DiscordLiveMessage,
                          Line)
from app.database.clock import utcnow

from .embeds import FOOTER, GREEN, GREY, ORANGE, RED, YELLOW
from .store import SessionFactory

log = logging.getLogger("aide.bot")

NAME = DiscordFeed.NETWORK_BOARD.value
BOARD_EVERY = 30  # seconds
TEXT_MAX = 4000  # Discord: 4096 in a description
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
COLORS = {"NORMAL": GREEN, "WORKS": YELLOW, "DISRUPTED": ORANGE, "CLOSED": RED}


def _epoch(moment: datetime) -> int:
    return int(moment.replace(tzinfo=timezone.utc).timestamp())


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= NOTICE_MAX else text[: NOTICE_MAX - 1] + "…"


def board_content(db: Session) -> dict[str, Any]:
    """What the board shows: title, text, colour, and the next changes."""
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
            if len(text) + len(row) + 40 > TEXT_MAX:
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


# The database


@dataclass
class Target:
    channel_id: Optional[int]  # None: the board is switched off
    message_id: Optional[int]
    posted_in: Optional[int]  # the channel of the message posted last
    content_hash: Optional[str]
    content: dict[str, Any]


def read_target(make_session: SessionFactory) -> Target:
    with make_session() as db:
        feed = db.get(DiscordFeedChannel, NAME)
        live = db.get(DiscordLiveMessage, NAME)
        on = feed is not None and feed.enabled and feed.channel_id
        return Target(
            channel_id=int(feed.channel_id) if on else None,
            message_id=int(live.message_id) if live else None,
            posted_in=int(live.channel_id) if live else None,
            content_hash=live.content_hash if live else None,
            content=board_content(db) if on else {},
        )


def save_message(
    make_session: SessionFactory, channel_id: int, message_id: int, digest: str
) -> None:
    with make_session() as db:
        live = db.get(DiscordLiveMessage, NAME)
        if live is None:
            live = DiscordLiveMessage(name=NAME)
            db.add(live)
        live.channel_id = str(channel_id)
        live.message_id = str(message_id)
        live.content_hash = digest
        db.commit()


def forget_message(make_session: SessionFactory) -> None:
    with make_session() as db:
        db.query(DiscordLiveMessage).filter(DiscordLiveMessage.name == NAME).delete()
        db.commit()


# Discord

ChannelLookup = Callable[[int], Awaitable[Optional[Any]]]


class Board:
    def __init__(
        self, make_session: SessionFactory, site_url: str, find_channel: ChannelLookup
    ) -> None:
        self.make_session = make_session
        self.site_url = site_url
        self.find_channel = find_channel

    async def refresh(self) -> str:
        """Bring the board up to date; says what it did (for the tests and
        the log): "off", "same", "edited", "posted", "removed", "failed"."""
        target = await asyncio.to_thread(read_target, self.make_session)
        if target.channel_id is None:
            if target.message_id is None:
                return "off"
            # Switched off: the message goes (it would show an old state)
            await self._delete(target.posted_in, target.message_id)
            await asyncio.to_thread(forget_message, self.make_session)
            return "removed"
        digest = content_hash(target.content)
        same_place = target.posted_in == target.channel_id
        if same_place and target.content_hash == digest:
            return "same"
        embed = build_board_embed(target.content, self.site_url)
        quiet = discord.AllowedMentions.none()
        try:
            channel = await self.find_channel(target.channel_id)
            if channel is None:
                return "failed"
            if same_place and target.message_id is not None:
                try:
                    await channel.get_partial_message(target.message_id).edit(
                        embed=embed, allowed_mentions=quiet
                    )
                    await asyncio.to_thread(
                        save_message,
                        self.make_session,
                        target.channel_id,
                        target.message_id,
                        digest,
                    )
                    return "edited"
                except discord.NotFound:
                    pass  # deleted on Discord: posted again below
            elif target.message_id is not None:
                await self._delete(target.posted_in, target.message_id)
            sent = await channel.send(embed=embed, allowed_mentions=quiet)
        except (discord.HTTPException, aiohttp.ClientError, asyncio.TimeoutError):
            log.exception("The network board could not be updated")
            return "failed"
        await asyncio.to_thread(
            save_message, self.make_session, target.channel_id, sent.id, digest
        )
        return "posted"

    async def _delete(self, channel_id: Optional[int], message_id: int) -> None:
        if channel_id is None:
            return
        try:
            channel = await self.find_channel(channel_id)
            if channel is not None:
                await channel.get_partial_message(message_id).delete()
        except (discord.HTTPException, aiohttp.ClientError, asyncio.TimeoutError):
            pass  # already gone, or not ours to delete any more
