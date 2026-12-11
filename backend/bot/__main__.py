"""python -m bot (from backend/): runs the Discord bot until Ctrl+C."""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import discord

from .api import HttpApi, SiteWatch
from .client import AideBot
from .config import ConfigError, NotConfigured, load_config

LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "bot.log"


def setup_logger(name: str, log_file: Path, level: int = logging.DEBUG):
    """Console and file, as the site's own logs (app/core/logger.py: the bot
    does not import the site's code)."""
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    logger = logging.getLogger(name)
    logger.setLevel(level)
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    logger.addHandler(console)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    file = RotatingFileHandler(log_file, maxBytes=10485760, backupCount=5)
    file.setFormatter(formatter)
    logger.addHandler(file)
    return logger


def main() -> int:
    log = setup_logger("aide.bot", LOG_FILE)
    # discord.py's own messages (connection, rate limits) in the same file
    setup_logger("discord", LOG_FILE, level=logging.INFO)
    try:
        config = load_config()
    except NotConfigured:
        log.info("No DISCORD_BOT_TOKEN: the Discord bot is not used, nothing to do")
        return 0
    except ConfigError as exc:
        log.error("%s (backend/app/config/.env, see the README)", exc)
        return 2

    # A second bot is refused by the site (it reports which bot it is)
    log.info("Starting the bot for %s (site API %s)", config.site_url, config.api_url)
    api = HttpApi(config.api_url, config.api_key, SiteWatch())
    if config.forum_import:
        log.info("Copying the schematics forum to the site (Message Content intent)")
    try:
        AideBot(config, api).run(config.token, log_handler=None)
    except discord.PrivilegedIntentsRequired:
        log.error(
            "Discord refuses the Message Content intent: tick it in the developer "
            "portal (Bot tab), or set DISCORD_FORUM_IMPORT=0 (see the README)"
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
