"""People of the Discord server who have no site account yet, but whose
action on Discord changed the site: a schematic published in the forum, or
a new version of one.

Only what the site shows is kept: the Discord id (to give the history to
the account they create later) and their name. Reading, answering or
reacting on Discord never makes one. A ghost cannot log in: it is not a
user. When the person links Discord to an account (or signs up with
Discord), what the ghost published goes to that account and the ghost is
deleted (app.crud.discord_ghost.adopt); it is deleted as well once nothing
of it is left on the site.
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..clock import utcnow
from ..database import Base


class DiscordGhost(Base):
    __tablename__ = "discord_ghosts"

    ghost_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    discord_id: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    # As Discord showed it at their last action on the site
    discord_username: Mapped[str] = mapped_column(String(100), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    last_action_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )

    def __repr__(self) -> str:
        return f"<DiscordGhost(id={self.ghost_id}, discord_id={self.discord_id})>"
