from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..clock import utcnow
from ..database import Base


class ServerEvent(Base):
    """An event of the server (`faction_id` null, written by admins) or
    organised by a faction (written by those who write its announcements).

    Every event is public. The bot announces it on Discord, creates the
    matching Discord event, and reminds the channel an hour before.
    """

    __tablename__ = "server_events"
    __table_args__ = (Index("ix_server_events_starts_at", "starts_at"),)

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    faction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("factions.faction_id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    # Markdown
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Where: a name, and optionally a point of the map
    place: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    dimension: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    x: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    z: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    author_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    # Cancelled events stay listed (crossed out) until they would have ended
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Written by the bot: the Discord event, what it shows (sha256), and
    # when the reminder was posted
    discord_event_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    discord_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reminded_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    author = relationship("User", foreign_keys=[author_user_id])
    faction = relationship("Faction", foreign_keys=[faction_id])

    @property
    def author_name(self) -> Optional[str]:
        return self.author.username if self.author else None

    @property
    def faction_name(self) -> Optional[str]:
        return self.faction.name if self.faction else None

    def __repr__(self) -> str:
        return f"<ServerEvent {self.event_id} {self.title!r}>"
