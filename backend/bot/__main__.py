"""python -m bot (from backend/): runs the Discord bot until Ctrl+C."""

import logging
import sys
from pathlib import Path

from app.core.logger import setup_logger
from app.database import SessionLocal

from . import store
from .client import AideBot
from .config import ConfigError, NotConfigured, load_config

LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "bot.log"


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

    # Held until the bot stops: a second bot would post everything twice
    lock = SessionLocal()
    try:
        if not store.take_lock(lock):
            log.error("Another bot is already running on this database")
            return 3
        log.info("Starting the bot for %s", config.site_url)
        AideBot(config, SessionLocal).run(config.token, log_handler=None)
    finally:
        lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
