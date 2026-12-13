"""The bot itself: connects to Discord, posts the outbox, reports. All it
knows of the site comes from the site's internal API (api.py).

It asks Discord for no privileged intent (no member list, no presence),
except "Message Content" when DISCORD_FORUM_IMPORT=1: then it reads the
schematics forum, and only it, to copy its posts to the site (forum.py).
It needs these permissions only: view channels, send messages, send
messages in threads (the posts of a forum channel), embed links, and read
message history for the forum import. It stays on the configured server:
invited anywhere else, it leaves.
"""

import asyncio
import logging
import secrets
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks

from .api import Api, ApiRefused, ApiUnavailable
from .avatars import AvatarSync
from .board import BOARD_EVERY, Board
from .config import BotConfig
from .embeds import build_embed
from .events import EVENTS_EVERY, EventSync
from .forum import ForumWatch
from .slash import SlashCommands

log = logging.getLogger("aide.bot")

# How often the outbox is read, the status reported, and the site's
# health looked at
# The feed of private messages (app/crud/discord.py, DIRECT_MESSAGE)
DIRECT_MESSAGE = "direct_message"

OUTBOX_EVERY = 5  # seconds
STATUS_EVERY = 60  # seconds
WATCH_EVERY = 30  # seconds
# The channels are read again every 10 minutes: a role given to the bot
# (it gets no event for that, without the privileged member intent)
SYNC_EVERY = 10

# A text channel, a forum or a forum post
ChannelLookup = Callable[[int], Awaitable[Optional[Any]]]


class PermanentError(Exception):
    """Trying again cannot help: the message is given up at once."""


@dataclass(frozen=True)
class Message:
    """A message to post, as the site gives it."""

    outbox_id: int
    channel_id: int
    payload: dict[str, Any]
    attempts: int
    feed: str = ""
    emblem_token: Optional[str] = None

    @classmethod
    def from_api(cls, row: dict[str, Any]) -> "Message":
        return cls(
            outbox_id=int(row["outbox_id"]),
            channel_id=int(row["channel_id"]),
            payload=dict(row["payload"]),
            attempts=int(row["attempts"]),
            feed=str(row.get("feed") or ""),
            emblem_token=row.get("emblem_token"),
        )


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
        api: Api,
        site_url: str,
        find_channel: ChannelLookup,
        find_user: Optional[ChannelLookup] = None,
    ) -> None:
        self.api = api
        self.site_url = site_url
        self.find_channel = find_channel
        self.find_user = find_user

    async def run_once(self) -> int:
        """Post what is due; returns how many messages were posted."""
        rows = await self.api.call("GET", "/internal/bot/outbox")
        posted = 0
        for row in rows:
            if await self.post(Message.from_api(row)):
                posted += 1
        return posted

    async def post(self, message: Message) -> bool:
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
            embed = build_embed(message.payload, self.site_url, message.emblem_token)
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
        await self.api.call("POST", f"/internal/bot/outbox/{message.outbox_id}/sent")
        return True

    async def deliver(
        self, channel: Any, message: Message, embed: discord.Embed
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
            found = await self.api.call(
                "GET",
                f"/internal/bot/threads/{key}",
                params={"channel_id": str(channel.id)},
            )
            thread_id = int(found["thread_id"]) if found["thread_id"] else None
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
            await self.api.call(
                "PUT",
                f"/internal/bot/threads/{key}",
                json={
                    "channel_id": str(channel.id),
                    "thread_id": str(created.thread.id),
                },
            )

    async def _failed(self, message: Message, exc: Exception, permanent: bool) -> None:
        error = f"{type(exc).__name__}: {exc}"
        answer = await self.api.call(
            "POST",
            f"/internal/bot/outbox/{message.outbox_id}/failed",
            json={"error": error[:2000], "permanent": permanent},
        )
        status = answer["status"]
        log.warning(
            "Message %s not posted (%s), now %s", message.outbox_id, error, status
        )


def seen_channels(guild: discord.Guild) -> list[dict[str, Any]]:
    """The text channels of the server, and whether the bot may post there."""
    me = guild.me
    channels = []
    for channel in guild.text_channels:
        perms = channel.permissions_for(me)
        channels.append(
            {
                "channel_id": str(channel.id),
                "name": channel.name,
                "category": channel.category.name if channel.category else None,
                "position": channel.position,
                "can_post": perms.view_channel
                and perms.send_messages
                and perms.embed_links,
            }
        )
    for forum in guild.forums:
        perms = forum.permissions_for(me)
        channels.append(
            {
                "channel_id": str(forum.id),
                "name": forum.name,
                "category": forum.category.name if forum.category else None,
                "position": forum.position,
                # Opening a post, and writing in the posts already open
                "can_post": perms.view_channel
                and perms.send_messages
                and perms.send_messages_in_threads
                and perms.embed_links,
                "kind": "forum",
            }
        )
    return channels


class AideBot(discord.Client):
    def __init__(self, config: BotConfig, api: Api) -> None:
        intents = discord.Intents.none()
        intents.guilds = True  # the server, its channels and roles
        if config.forum_import:
            # The messages of the schematics forum, with their text and files
            intents.guild_messages = True
            intents.message_content = True
        super().__init__(
            intents=intents, allowed_mentions=discord.AllowedMentions.none()
        )
        self.config = config
        self.api = api
        # Who this bot is, for the site: a second one is refused
        self.instance_id = secrets.token_hex(16)
        # Where to say the site stopped answering: the site tells (feed
        # "site_status"), remembered for when it does not answer any more
        self.site_status_channel: Optional[int] = config.alert_channel_id
        self.courier = Courier(
            api, config.site_url, self._find_channel, self._find_user
        )
        self.board = Board(api, config.site_url, self._find_channel)
        self.events = EventSync(api, lambda: self.guild)
        self.forum = ForumWatch(api, config.guild_id)
        self.avatars = AvatarSync(api)
        self._reports = 0
        self.tree = app_commands.CommandTree(self)
        self.slash = SlashCommands(self.tree, api, config.site_url, config.guild_id)

    @property
    def guild(self) -> Optional[discord.Guild]:
        return self.get_guild(self.config.guild_id)

    async def setup_hook(self) -> None:
        self.post_outbox.start()
        self.update_board.start()
        self.sync_events.start()
        self.report.start()
        self.watch_site.start()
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

    async def close(self) -> None:
        try:
            await self.api.call(
                "POST", "/internal/bot/stopped", json={"instance_id": self.instance_id}
            )
        except (ApiUnavailable, ApiRefused) as exc:
            # The site frees the lease by itself after a while
            log.info("Could not tell the site the bot stopped: %s", exc)
        await self.api.close()
        await super().close()

    async def _sync(self) -> None:
        guild = self.guild
        if guild is None:
            return
        await self.api.call("PUT", "/internal/bot/channels", json=seen_channels(guild))

    async def _sync_soon(self) -> None:
        """_sync from a Discord event: the site may be down or refuse, which
        must not end in a traceback. The status loop sends the channels again
        every few minutes, so a missed update is only late."""
        try:
            await self._sync()
        except ApiUnavailable as exc:
            log.warning("Channels not sent, the site does not answer (%s)", exc)
        except ApiRefused as exc:
            log.warning("Channels not sent, the site refused (%s)", exc)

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
        try:
            await self._report()
            await self._sync()
        except ApiUnavailable as exc:
            log.error(
                "The site does not answer at %s (%s): trying again every minute. "
                "Check AIDE_API_URL in backend/bot/.env (the site's port)",
                self.config.api_url,
                exc,
            )
        except ApiRefused as exc:
            log.error("The site refused the channels (%s)", exc)

    async def on_interaction(self, interaction: discord.Interaction) -> None:
        """Clicks on the buttons of the bot's messages (the slash commands
        are answered by the command tree). Any interaction on the server
        shows the player's profile picture: the site may want it."""
        user = interaction.user
        if interaction.guild_id == self.config.guild_id and not user.bot:
            # The global picture, as Discord's login gives it (not the one
            # a member may set for this server only)
            avatar = user.avatar.key if user.avatar is not None else None
            self.avatars.seen(user.id, avatar)
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = str((interaction.data or {}).get("custom_id", ""))
        if custom_id.startswith("aide:"):
            await self.slash.on_button(interaction, custom_id)

    # The schematics forum, copied to the site (forum.py)
    async def on_message(self, message: discord.Message) -> None:
        try:
            await self.forum.on_message(message)
        except Exception:
            log.exception("Reading a forum message failed")

    async def on_raw_message_edit(self, payload) -> None:
        # Only the first message of a post (its id is the post's)
        if payload.message_id != payload.channel_id or self.forum.forum_id is None:
            return
        try:
            thread = self.get_channel(payload.channel_id)
            if thread is None:
                thread = await self.fetch_channel(payload.channel_id)
            await self.forum.on_starter_edit(thread, dict(payload.data))
        except Exception:
            log.exception("Reading a forum post's change failed")

    async def on_thread_update(self, before, after) -> None:
        try:
            await self.forum.on_thread_update(before, after)
        except Exception:
            log.exception("Reading a forum post's change failed")

    async def on_raw_thread_delete(self, payload) -> None:
        try:
            await self.forum.on_thread_delete(payload.thread_id, payload.parent_id)
        except Exception:
            log.exception("Reading a forum post's deletion failed")

    async def on_guild_join(self, guild: discord.Guild) -> None:
        if guild.id != self.config.guild_id:
            log.warning("Invited to %s (%s): leaving", guild.name, guild.id)
            await guild.leave()
        else:
            await self._sync_soon()

    # The list of channels follows the server
    async def on_guild_channel_create(self, channel) -> None:
        await self._sync_soon()

    async def on_guild_channel_delete(self, channel) -> None:
        await self._sync_soon()

    async def on_guild_channel_update(self, before, after) -> None:
        await self._sync_soon()

    async def on_guild_role_update(self, before, after) -> None:
        # Permissions may have changed where the bot can post
        await self._sync_soon()

    async def _report(self) -> None:
        guild = self.guild
        try:
            answer = await self.api.call(
                "POST",
                "/internal/bot/status",
                json={
                    "instance_id": self.instance_id,
                    "guild_id": str(guild.id) if guild else None,
                    "guild_name": guild.name if guild else None,
                },
            )
        except ApiRefused as exc:
            if exc.status == 409:
                log.error("Another bot is already running on this site: stopping")
            elif exc.status == 403:
                log.error(
                    "The site refuses the bot's key (AIDE_BOT_API_KEY): generate "
                    "one in the Discord tab of the administration. Stopping"
                )
            else:
                log.error("The site refuses the bot's status (%s): stopping", exc)
            await self.close()
            return
        forum = answer.get("schematics_forum_id")
        self.forum.forum_id = int(forum) if forum and self.config.forum_import else None
        channel = answer.get("site_status_channel_id")
        if channel:
            self.site_status_channel = int(channel)
        elif self.config.alert_channel_id is None:
            self.site_status_channel = None

    @tasks.loop(seconds=OUTBOX_EVERY)
    async def post_outbox(self) -> None:
        if self.guild is None:
            return
        try:
            posted = await self.courier.run_once()
        except ApiUnavailable:
            return  # the site does not answer: watch_site says so
        except Exception:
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
        except ApiUnavailable:
            return
        except Exception:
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
        except ApiUnavailable:
            return
        except Exception:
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
        except ApiUnavailable:
            pass  # watch_site says so
        except Exception:
            log.exception("Reporting the status failed")

    @tasks.loop(seconds=WATCH_EVERY)
    async def watch_site(self) -> None:
        """Say on Discord that the site stopped answering, and when it
        answers again (api.SiteWatch decides when)."""
        text = self.api.watch.due()
        if text is None:
            return
        log.warning("Site status: %s", text)
        if self.site_status_channel is None:
            return
        try:
            channel = await self._find_channel(self.site_status_channel)
            if channel is not None:
                await channel.send(
                    text, allowed_mentions=discord.AllowedMentions.none()
                )
        except (PermanentError, discord.HTTPException, aiohttp.ClientError, OSError):
            log.exception("The site status could not be posted")

    @watch_site.before_loop
    async def _before_watch(self) -> None:
        await self.wait_until_ready()

    @report.before_loop
    async def _before_report(self) -> None:
        await self.wait_until_ready()
