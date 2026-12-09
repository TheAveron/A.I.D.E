"""The bot itself: connects to Discord, posts the outbox, reports.

It asks Discord for no privileged intent (no message content, no member
list, no presence) and needs these permissions only: view channels, send
messages, send messages in threads (the posts of a forum channel), embed
links. It stays on the configured server: invited anywhere
else, it leaves.
"""

import asyncio
import logging
from typing import Any, Awaitable, Callable, Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks

from app.crud.discord import DIRECT_MESSAGE

from . import store
from .board import BOARD_EVERY, Board
from .config import BotConfig
from .embeds import build_embed
from .events import EVENTS_EVERY, EventSync
from .slash import SlashCommands

log = logging.getLogger("aide.bot")

# How often the outbox is read, and the status written
OUTBOX_EVERY = 5  # seconds
STATUS_EVERY = 60  # seconds
# The channels are read again every 10 minutes: a role given to the bot
# (it gets no event for that, without the privileged member intent)
SYNC_EVERY = 10
# Sent messages are purged once an hour (every 60 status reports)
PURGE_EVERY = 60

# A text channel, a forum or a forum post
ChannelLookup = Callable[[int], Awaitable[Optional[Any]]]


class PermanentError(Exception):
    """Trying again cannot help: the message is given up at once."""


BUTTON_STYLES = {
    "success": discord.ButtonStyle.success,
    "danger": discord.ButtonStyle.danger,
}


def build_view(payload: dict[str, Any]) -> Optional[discord.ui.View]:
    """The buttons of a message (a join request: Accepter / Refuser). Their
    clicks reach the bot as interactions (AideBot.on_interaction), even
    after a restart: the view needs no memory."""
    buttons = [
        b
        for b in payload.get("buttons") or []
        if str(b.get("custom_id", "")).startswith("aide:")
        and len(str(b["custom_id"])) <= 100
    ]
    if not buttons:
        return None
    view = discord.ui.View(timeout=None)
    for b in buttons[:5]:
        view.add_item(
            discord.ui.Button(
                custom_id=str(b["custom_id"]),
                label=str(b.get("label") or "?")[:80],
                style=BUTTON_STYLES.get(
                    str(b.get("style")), discord.ButtonStyle.secondary
                ),
            )
        )
    return view


class Courier:
    """Posts the messages of the outbox (no Discord connection of its own:
    `find_channel` gives the channel to post to)."""

    def __init__(
        self,
        make_session: store.SessionFactory,
        site_url: str,
        find_channel: ChannelLookup,
        find_user: Optional[ChannelLookup] = None,
    ) -> None:
        self.make_session = make_session
        self.site_url = site_url
        self.find_channel = find_channel
        self.find_user = find_user

    async def run_once(self) -> int:
        """Post what is due; returns how many messages were posted."""
        messages = await asyncio.to_thread(store.due_messages, self.make_session)
        if not messages:
            return 0
        faction_ids = [
            int(m.payload["faction"]["faction_id"])
            for m in messages
            if m.payload.get("faction")
        ]
        emblems = await asyncio.to_thread(
            store.emblem_tokens, self.make_session, faction_ids
        )
        posted = 0
        for message in messages:
            if await self.post(message, emblems):
                posted += 1
        return posted

    async def post(self, message: store.Message, emblems: dict[int, str]) -> bool:
        try:
            if message.feed == DIRECT_MESSAGE:
                # A private message: channel_id is the person's Discord id
                if self.find_user is None:
                    raise PermanentError("Private messages are not set up")
                channel = await self.find_user(message.channel_id)
            else:
                channel = await self.find_channel(message.channel_id)
            if channel is None:
                raise PermanentError("Channel not found on the server")
            faction = message.payload.get("faction") or {}
            embed = build_embed(
                message.payload,
                self.site_url,
                emblems.get(int(faction["faction_id"])) if faction else None,
            )
            await self.deliver(channel, message, embed)
        except (PermanentError, discord.Forbidden, discord.NotFound) as exc:
            await self._failed(message, exc, permanent=True)
            return False
        except discord.HTTPException as exc:
            # 4xx: Discord refuses this message as it is; 5xx: try again
            await self._failed(message, exc, permanent=exc.status < 500)
            return False
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
            await self._failed(message, exc, permanent=False)
            return False
        await asyncio.to_thread(store.mark_sent, self.make_session, message.outbox_id)
        return True

    async def deliver(
        self, channel: Any, message: store.Message, embed: discord.Embed
    ) -> None:
        """Post in a text channel; in a forum, in the post of the thing the
        message is about (opened by its first message)."""
        quiet = discord.AllowedMentions.none()
        if getattr(channel, "type", None) != discord.ChannelType.forum:
            view = build_view(message.payload)
            if view is not None:
                await channel.send(embed=embed, view=view, allowed_mentions=quiet)
            else:
                await channel.send(embed=embed, allowed_mentions=quiet)
            return
        thread = message.payload.get("thread") or {}
        key = thread.get("key")
        if key:
            thread_id = await asyncio.to_thread(
                store.thread_of, self.make_session, key, channel.id
            )
            if thread_id is not None:
                try:
                    post = await self.find_channel(thread_id)
                except discord.NotFound:
                    post = None  # deleted on Discord: a new post
                if post is not None:
                    await post.send(embed=embed, allowed_mentions=quiet)
                    return
        name = str(thread.get("name") or message.payload.get("title") or "A.I.D.E")
        created = await channel.create_thread(
            name=name[:100], embed=embed, allowed_mentions=quiet
        )
        if key:
            await asyncio.to_thread(
                store.save_thread,
                self.make_session,
                key,
                channel.id,
                created.thread.id,
            )

    async def _failed(
        self, message: store.Message, exc: Exception, permanent: bool
    ) -> None:
        error = f"{type(exc).__name__}: {exc}"
        status = await asyncio.to_thread(
            store.mark_failed, self.make_session, message.outbox_id, error, permanent
        )
        log.warning(
            "Message %s not posted (%s), now %s", message.outbox_id, error, status
        )


def seen_channels(guild: discord.Guild) -> list[store.SeenChannel]:
    """The text channels of the server, and whether the bot may post there."""
    me = guild.me
    channels = []
    for channel in guild.text_channels:
        perms = channel.permissions_for(me)
        channels.append(
            store.SeenChannel(
                channel_id=channel.id,
                name=channel.name,
                category=channel.category.name if channel.category else None,
                position=channel.position,
                can_post=perms.view_channel
                and perms.send_messages
                and perms.embed_links,
            )
        )
    for forum in guild.forums:
        perms = forum.permissions_for(me)
        channels.append(
            store.SeenChannel(
                channel_id=forum.id,
                name=forum.name,
                category=forum.category.name if forum.category else None,
                position=forum.position,
                # Opening a post, and writing in the posts already open
                can_post=perms.view_channel
                and perms.send_messages
                and perms.send_messages_in_threads
                and perms.embed_links,
                kind="forum",
            )
        )
    return channels


class AideBot(discord.Client):
    def __init__(self, config: BotConfig, make_session: store.SessionFactory) -> None:
        intents = discord.Intents.none()
        intents.guilds = True  # the server, its channels and roles
        super().__init__(
            intents=intents, allowed_mentions=discord.AllowedMentions.none()
        )
        self.config = config
        self.make_session = make_session
        self.courier = Courier(
            make_session, config.site_url, self._find_channel, self._find_user
        )
        self.board = Board(make_session, config.site_url, self._find_channel)
        self.events = EventSync(make_session, config.site_url, lambda: self.guild)
        self._reports = 0
        self.tree = app_commands.CommandTree(self)
        self.slash = SlashCommands(
            self.tree, make_session, config.site_url, config.guild_id
        )

    @property
    def guild(self) -> Optional[discord.Guild]:
        return self.get_guild(self.config.guild_id)

    async def setup_hook(self) -> None:
        self.post_outbox.start()
        self.update_board.start()
        self.sync_events.start()
        self.report.start()
        try:
            await self.slash.sync()
        except discord.HTTPException as exc:
            # Mostly: invited without the "applications.commands" scope. The
            # posts still work; the commands wait for a new invitation.
            log.error("Slash commands not registered (%s): see the README", exc)

    async def _find_channel(self, channel_id: int) -> Optional[discord.abc.Messageable]:
        channel = self.get_channel(channel_id)
        if channel is None:
            channel = await self.fetch_channel(channel_id)
        # Only the channels of the configured server
        guild = getattr(channel, "guild", None)
        if guild is None or guild.id != self.config.guild_id:
            raise PermanentError("Channel outside the Discord server of the site")
        if not isinstance(channel, (discord.abc.Messageable, discord.ForumChannel)):
            raise PermanentError("Not a text channel")
        return channel

    async def _find_user(self, user_id: int) -> Optional[discord.User]:
        """Someone to write to privately (Discord refuses with Forbidden when
        they closed their private messages: given up, never tried again)."""
        return self.get_user(user_id) or await self.fetch_user(user_id)

    async def _sync(self) -> None:
        guild = self.guild
        if guild is None:
            return
        await asyncio.to_thread(
            store.sync_channels, self.make_session, seen_channels(guild)
        )

    async def on_ready(self) -> None:
        for guild in self.guilds:
            if guild.id != self.config.guild_id:
                log.warning(
                    "Leaving %s (%s): not the server of the site", guild.name, guild.id
                )
                await guild.leave()
        if self.guild is None:
            log.error(
                "The bot is not on the server %s: invite it (see the README)",
                self.config.guild_id,
            )
            return
        log.info("Connected to %s as %s", self.guild.name, self.user)
        await self._sync()
        await self._report()

    async def on_interaction(self, interaction: discord.Interaction) -> None:
        """Clicks on the buttons of the bot's messages (the slash commands
        are answered by the command tree)."""
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = str((interaction.data or {}).get("custom_id", ""))
        if custom_id.startswith("aide:"):
            await self.slash.on_button(interaction, custom_id)

    async def on_guild_join(self, guild: discord.Guild) -> None:
        if guild.id != self.config.guild_id:
            log.warning("Invited to %s (%s): leaving", guild.name, guild.id)
            await guild.leave()
        else:
            await self._sync()

    # The list of channels follows the server
    async def on_guild_channel_create(self, channel) -> None:
        await self._sync()

    async def on_guild_channel_delete(self, channel) -> None:
        await self._sync()

    async def on_guild_channel_update(self, before, after) -> None:
        await self._sync()

    async def on_guild_role_update(self, before, after) -> None:
        # Permissions may have changed where the bot can post
        await self._sync()

    async def _report(self) -> None:
        guild = self.guild
        await asyncio.to_thread(
            store.report_status,
            self.make_session,
            guild.id if guild else None,
            guild.name if guild else None,
        )

    @tasks.loop(seconds=OUTBOX_EVERY)
    async def post_outbox(self) -> None:
        if self.guild is None:
            return
        try:
            posted = await self.courier.run_once()
        except Exception:  # the database is down...: try again next round
            log.exception("Reading the outbox failed")
            return
        if posted:
            log.info("%s message(s) posted", posted)

    @post_outbox.before_loop
    async def _before_outbox(self) -> None:
        await self.wait_until_ready()

    @tasks.loop(seconds=BOARD_EVERY)
    async def update_board(self) -> None:
        if self.guild is None:
            return
        try:
            done = await self.board.refresh()
        except Exception:  # the database is down...: try again next round
            log.exception("Updating the network board failed")
            return
        if done in ("edited", "posted", "removed"):
            log.info("Network board %s", done)

    @tasks.loop(seconds=EVENTS_EVERY)
    async def sync_events(self) -> None:
        if self.guild is None:
            return
        try:
            done = await self.events.refresh()
        except Exception:  # the database is down...: try again next round
            log.exception("Updating the events failed")
            return
        changed = {k: v for k, v in done.items() if v}
        if changed:
            log.info("Events: %s", changed)

    @sync_events.before_loop
    async def _before_events(self) -> None:
        await self.wait_until_ready()

    @update_board.before_loop
    async def _before_board(self) -> None:
        await self.wait_until_ready()

    @tasks.loop(seconds=STATUS_EVERY)
    async def report(self) -> None:
        try:
            await self._report()
            self._reports += 1
            if self._reports % SYNC_EVERY == 0:
                await self._sync()
            if self._reports % PURGE_EVERY == 0:
                await asyncio.to_thread(store.purge_sent, self.make_session)
        except Exception:
            log.exception("Reporting the status failed")

    @report.before_loop
    async def _before_report(self) -> None:
        await self.wait_until_ready()
