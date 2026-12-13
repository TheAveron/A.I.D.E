"""The players' Discord profile pictures, for the site.

Without the privileged "members" intent the bot is not told when a picture
changes; but every interaction (a slash command, a button, a field typed in)
carries the player's current one. The bot tells the site when it differs
from what it last told it, in the background: the answer to the player never
waits for it. The site keeps the hash of linked accounts only.
"""

import asyncio
import logging
from typing import Optional

from .api import Api, ApiError

log = logging.getLogger("aide.bot")

# Players remembered at most (a picture told again after that costs nothing)
REMEMBERED = 5000


class AvatarSync:
    def __init__(self, api: Api) -> None:
        self.api = api
        self._told: dict[int, Optional[str]] = {}
        self._tasks: set[asyncio.Task] = set()

    def seen(self, discord_id: int, avatar: Optional[str]) -> None:
        """A player's picture as an interaction showed it (its hash, None for
        Discord's default one)."""
        if discord_id in self._told and self._told[discord_id] == avatar:
            return
        if len(self._told) >= REMEMBERED:
            self._told.clear()
        self._told[discord_id] = avatar
        task = asyncio.get_running_loop().create_task(self._tell(discord_id, avatar))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _tell(self, discord_id: int, avatar: Optional[str]) -> None:
        try:
            await self.api.call(
                "POST",
                "/internal/bot/avatars",
                json={"discord_id": str(discord_id), "avatar": avatar},
            )
        except ApiError as exc:
            # Told again at the next interaction
            self._told.pop(discord_id, None)
            log.debug("Avatar of %s not sent: %s", discord_id, exc)
