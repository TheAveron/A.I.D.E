"""The database sessions of the slash commands (synchronous: they run in a
thread, see slash.py). Everything else the bot knows of the site comes from
its internal API (api.py); the commands move there too.
"""

from typing import Callable

from sqlalchemy.orm import Session

SessionFactory = Callable[[], Session]
