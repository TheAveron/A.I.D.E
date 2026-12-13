from datetime import datetime
from typing import Optional

from sqlalchemy import (Boolean, DateTime, ForeignKey, Index, Integer, String,
                        Text, false)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..clock import utcnow
from ..database import Base


class Announcement(Base):
    """A message to the whole server (`faction_id` null) or to one faction."""

    __tablename__ = "announcements"
    __table_args__ = (Index("ix_announcements_faction", "faction_id"),)

    announcement_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    faction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("factions.faction_id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    # Markdown
    content: Mapped[str] = mapped_column(Text, nullable=False)
    pinned: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # A faction's announcement that everybody may read, and that is sent to
    # the faction's followers (crud/follow.py). Server ones are all public.
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # Not shown any more from this moment on (null: stays up)
    ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    author_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )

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

    def is_active(self, now: Optional[datetime] = None) -> bool:
        return self.ends_at is None or self.ends_at > (now or utcnow())

    def __repr__(self) -> str:
        return f"<Announcement {self.announcement_id} faction={self.faction_id}>"
