"""The bot's way to the site: the backend's internal API, on the server
itself (AIDE_API_URL, http://127.0.0.1:8000 by default), with the bot's key.

The bot has no database access: what it posts, the channels it reports,
the board and the events all go through here. When the site does not answer,
SiteWatch says so on Discord, once, and again when it is back.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Protocol

import aiohttp

log = logging.getLogger("aide.bot")

TIMEOUT = 15  # seconds


class ApiError(Exception):
    def __init__(self, message: str, status: Optional[int] = None) -> None:
        super().__init__(message)
        self.status = status


class ApiUnavailable(ApiError):
    """The site does not answer (stopped, restarting, overloaded)."""


class ApiRefused(ApiError):
    """The site answered no (wrong key, another bot running, bad request)."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SiteWatch:
    """Whether the site answers, and what to say about it on Discord.

    Down: said once the site has not answered for `grace` (a restart is not
    an outage), and at most once every `quiet` (a site that keeps falling
    and coming back does not flood the channel). Back: said only after a
    "down" was said, with how long it lasted.
    """

    def __init__(
        self,
        grace: timedelta = timedelta(seconds=90),
        quiet: timedelta = timedelta(minutes=10),
    ) -> None:
        self.grace = grace
        self.quiet = quiet
        self.down_since: Optional[datetime] = None
        self.announced = False
        self.last_announced: Optional[datetime] = None
        self._back: Optional[tuple[datetime, datetime]] = None

    def failed(self, now: Optional[datetime] = None) -> None:
        if self.down_since is None:
            self.down_since = now or _now()

    def succeeded(self, now: Optional[datetime] = None) -> None:
        if self.down_since is not None and self.announced:
            self._back = (self.down_since, now or _now())
        self.down_since = None
        self.announced = False

    def due(self, now: Optional[datetime] = None) -> Optional[str]:
        """The message to post now, if any."""
        now = now or _now()
        if self._back is not None:
            since, until = self._back
            self._back = None
            minutes = max(1, round((until - since).total_seconds() / 60))
            return f"✅ Le site répond de nouveau (panne d'environ {minutes} min)."
        if (
            self.down_since is not None
            and not self.announced
            and now - self.down_since >= self.grace
            and (self.last_announced is None or now - self.last_announced >= self.quiet)
        ):
            self.announced = True
            self.last_announced = now
            since = int(self.down_since.timestamp())
            return (
                f"⚠️ Le site ne répond plus depuis <t:{since}:t>. "
                "Les publications attendent son retour."
            )
        return None


class Api(Protocol):
    watch: SiteWatch

    async def call(
        self,
        method: str,
        path: str,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
    ) -> Any:
        """The site's JSON answer (None for 204); ApiUnavailable when it does
        not answer, ApiRefused when it says no."""

    async def close(self) -> None:
        """Let go of the connections."""


@dataclass
class HttpApi:
    """The internal API over HTTP (aiohttp, which discord.py brings)."""

    base_url: str
    key: str
    watch: SiteWatch

    def __post_init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None

    def __repr__(self) -> str:
        # Never the key, even in a traceback or a log line
        return f"HttpApi(base_url={self.base_url!r})"

    async def call(
        self,
        method: str,
        path: str,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
    ) -> Any:
        if self._session is None:
            self._session = aiohttp.ClientSession(
                headers={"Authorization": f"Bot {self.key}"},
                timeout=aiohttp.ClientTimeout(total=TIMEOUT),
            )
        try:
            async with self._session.request(
                method, self.base_url + path, json=json, params=params
            ) as response:
                if response.status >= 500:
                    raise ApiUnavailable(f"HTTP {response.status}", response.status)
                if response.status >= 400:
                    raise ApiRefused(f"HTTP {response.status}", response.status)
                body = None if response.status == 204 else await response.json()
        except ApiUnavailable:
            self.watch.failed()
            raise
        except ApiRefused:
            self.watch.succeeded()
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
            self.watch.failed()
            raise ApiUnavailable(type(exc).__name__) from None
        self.watch.succeeded()
        return body

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None
