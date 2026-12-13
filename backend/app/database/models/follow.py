from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer
from sqlalchemy.orm import Mapped, mapped_column

from ..clock import utcnow
from ..database import Base


class Follow(Base):
    """A user follows a line, a station or a faction, to be told of what
    concerns it (crud/follow.py). Exactly one of the three targets is set."""

    __tablename__ = "follows"
    __table_args__ = (
        CheckConstraint(
            "(line_id IS NOT NULL)::int + (station_id IS NOT NULL)::int"
            " + (faction_id IS NOT NULL)::int = 1",
            name="ck_follows_one_target",
        ),
        Index("uq_follows_user_line", "user_id", "line_id", unique=True),
        Index("uq_follows_user_station", "user_id", "station_id", unique=True),
        Index("uq_follows_user_faction", "user_id", "faction_id", unique=True),
    )

    follow_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("lines.line_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    station_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("stations.station_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    faction_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("factions.faction_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
