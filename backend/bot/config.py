"""The bot's settings, from the environment or backend/app/config/.env
(the site's own file: one place for the secrets of the server).

- DISCORD_BOT_TOKEN: the bot's token (Discord developer portal, "Bot").
  Secret: whoever has it speaks as the bot.
- DISCORD_GUILD_ID: the id of the Cube Crusader Discord server. The bot
  works there only, even if somebody invites it elsewhere.
- AIDE_SITE_URL: the public address of the site, for the links in the
  messages (default https://cubecrusader.serveminecraft.net).
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / "app" / "config" / ".env"

DEFAULT_SITE_URL = "https://cubecrusader.serveminecraft.net"

_SNOWFLAKE = re.compile(r"^\d{17,20}$")


class ConfigError(Exception):
    """A setting is missing or wrong: the bot does not start."""


class NotConfigured(ConfigError):
    """No token at all: this server does not use the bot."""


@dataclass(frozen=True)
class BotConfig:
    token: str
    guild_id: int
    site_url: str

    def __repr__(self) -> str:
        # Never the token, even in a traceback or a log line
        return f"BotConfig(guild_id={self.guild_id}, site_url={self.site_url!r})"


def load_config(
    environ: "os._Environ[str] | dict[str, str] | None" = None,
) -> BotConfig:
    if environ is None:
        load_dotenv(ENV_FILE)
        environ = os.environ
    token = (environ.get("DISCORD_BOT_TOKEN") or "").strip()
    if not token:
        raise NotConfigured("DISCORD_BOT_TOKEN is not set")
    guild = (environ.get("DISCORD_GUILD_ID") or "").strip()
    if not _SNOWFLAKE.match(guild):
        raise ConfigError("DISCORD_GUILD_ID must be the id of the Discord server")
    site_url = (environ.get("AIDE_SITE_URL") or DEFAULT_SITE_URL).strip().rstrip("/")
    if not site_url.startswith(("https://", "http://")):
        raise ConfigError("AIDE_SITE_URL must start with https://")
    return BotConfig(token=token, guild_id=int(guild), site_url=site_url)
