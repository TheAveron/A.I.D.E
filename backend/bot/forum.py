"""The schematics forum, copied to the site: Discord is the main place to
publish, the site's gallery follows (app/crud/schematic_discord.py decides
what each message changes).

What leaves Discord, and only from the schematics forum the site gives:

- a message with a .nbt file (with its text and, for a new schematic, the
  post's first message and first image);
- a change of a post's title, tags or first message;
- the deletion of a post.

The other answers in a post never leave Discord: the bot sends nothing of
them. This needs the "Message Content" intent (without it Discord hides the
text and the files of the messages from the bot), asked for only with
DISCORD_FORUM_IMPORT=1.
"""

import base64
import logging
from typing import Any, Optional

import discord

from .api import Api, ApiRefused, ApiUnavailable

log = logging.getLogger("aide.bot")

# The site's limits (app/crud/schematic.py)
NBT_MAX = 5 * 1024 * 1024
IMAGE_MAX = 2 * 1024 * 1024
IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp")
TEXT_MAX = 4000

NO_FILE = (
    "Ce post n'a pas de fichier .nbt : il reste sur Discord. Envoie le .nbt "
    "dans un message de ce post pour l'ajouter à la galerie du site."
)
SITE_DOWN = (
    "Le site ne répond pas pour le moment : ce fichier n'a pas été repris. "
    "Renvoie-le un peu plus tard."
)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _nbt(message: Any) -> Optional[Any]:
    for attachment in message.attachments:
        if str(attachment.filename).lower().endswith(".nbt"):
            return attachment
    return None


def _image(message: Any) -> Optional[Any]:
    for attachment in message.attachments:
        kind = str(attachment.content_type or "").split(";")[0].strip().lower()
        if kind in IMAGE_TYPES and attachment.size <= IMAGE_MAX:
            return attachment
    return None


def _tags(thread: Any) -> list[str]:
    return [str(tag.name)[:50] for tag in getattr(thread, "applied_tags", [])][:20]


def _name(user: Any) -> str:
    return str(
        getattr(user, "global_name", None) or getattr(user, "name", None) or "?"
    )[:100]


class ForumWatch:
    """Follows the schematics forum (`forum_id`, given by the site with the
    bot's status; None: the site has none, or the import is off)."""

    def __init__(self, api: Api, guild_id: int) -> None:
        self.api = api
        self.guild_id = guild_id
        self.forum_id: Optional[int] = None

    def _in_forum(self, thread: Any) -> bool:
        guild = getattr(thread, "guild", None)
        return (
            self.forum_id is not None
            and getattr(thread, "parent_id", None) == self.forum_id
            and guild is not None
            and guild.id == self.guild_id
        )

    async def _starter_text(self, thread: Any) -> Optional[str]:
        """The post's first message: the schematic's description."""
        starter = getattr(thread, "starter_message", None)
        if starter is None:
            try:
                starter = await thread.fetch_message(thread.id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return None
        return str(starter.content or "")[:TEXT_MAX] or None

    async def on_message(self, message: Any) -> Optional[str]:
        """Send a message of the forum to the site; returns what was
        answered in the post (None: nothing)."""
        thread = message.channel
        if message.author.bot or not self._in_forum(thread):
            return None
        starter = message.id == thread.id
        nbt = _nbt(message)
        if nbt is None:
            # An answer, or a post without a file: nothing leaves Discord
            return await self._reply(message, NO_FILE) if starter else None
        owner = getattr(thread, "owner_id", None)
        payload: dict[str, Any] = {
            "forum_id": str(self.forum_id),
            "thread_id": str(thread.id),
            "message_id": str(message.id),
            "thread_owner_id": str(owner) if owner else None,
            "author_id": str(message.author.id),
            "author_name": _name(message.author),
            "thread_title": str(thread.name)[:100],
            "thread_tags": _tags(thread),
            "text": None if starter else (str(message.content or "")[:TEXT_MAX]),
        }
        if starter:
            payload["starter_text"] = str(message.content or "")[:TEXT_MAX] or None
        elif owner == message.author.id:
            # Maybe the file that turns the post into a schematic
            payload["starter_text"] = await self._starter_text(thread)
        if nbt.size > NBT_MAX:
            payload["file_too_large"] = True
        else:
            payload["file"] = {
                "name": str(nbt.filename)[:255],
                "data": _b64(await nbt.read()),
            }
            image = _image(message)
            if image is not None:
                payload["preview"] = {
                    "name": str(image.filename)[:255],
                    "data": _b64(await image.read()),
                }
        try:
            answer = await self.api.call(
                "POST", "/internal/bot/forum/messages", json=payload
            )
        except ApiUnavailable:
            return await self._reply(message, SITE_DOWN)
        except ApiRefused as exc:
            log.warning("The site refused the forum message %s: %s", message.id, exc)
            return None
        reply = answer.get("reply")
        if reply:
            return await self._reply(message, str(reply))
        return None

    async def _reply(self, message: Any, text: str) -> str:
        try:
            await message.reply(
                text,
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException as exc:
            log.warning("Could not answer in the forum post: %s", exc)
        return text

    async def on_starter_edit(self, thread: Any, data: dict[str, Any]) -> bool:
        """The first message of a post was edited (raw event: `data` is
        what Discord sent). Only a change of its text counts."""
        if not self._in_forum(thread) or "content" not in data:
            return False
        if (data.get("author") or {}).get("bot"):
            return False
        return await self._patch(
            thread, {"description": str(data.get("content") or "")[:TEXT_MAX]}
        )

    async def on_thread_update(self, before: Any, after: Any) -> bool:
        """The title or the tags of a post changed."""
        if not self._in_forum(after):
            return False
        if before.name == after.name and _tags(before) == _tags(after):
            return False
        return await self._patch(
            after, {"title": str(after.name)[:100], "tags": _tags(after)}
        )

    async def on_thread_delete(self, thread_id: int, parent_id: Optional[int]) -> bool:
        if self.forum_id is None or parent_id != self.forum_id:
            return False
        try:
            await self.api.call(
                "DELETE",
                f"/internal/bot/forum/posts/{int(thread_id)}",
                params={"forum_id": str(self.forum_id)},
            )
        except (ApiUnavailable, ApiRefused) as exc:
            log.warning(
                "The deletion of the post %s did not reach the site: %s", thread_id, exc
            )
            return False
        return True

    async def _patch(self, thread: Any, fields: dict[str, Any]) -> bool:
        try:
            await self.api.call(
                "PATCH",
                f"/internal/bot/forum/posts/{int(thread.id)}",
                json={"forum_id": str(self.forum_id), **fields},
            )
        except (ApiUnavailable, ApiRefused) as exc:
            log.warning(
                "The change of the post %s did not reach the site: %s", thread.id, exc
            )
            return False
        return True
