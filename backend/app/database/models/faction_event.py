from datetime import datetime
from typing import Optional

from sqlalchemy import (Boolean, DateTime, ForeignKey, Index, Integer, String,
                        false)
from sqlalchemy.orm import Mapped, mapped_column

from ..clock import utcnow
from ..database import Base


class FactionEvent(Base):
    """Something that happened in a faction, for its members to read.

    Not the staff audit trail (admin_audit_log): this one is the faction's
    own activity feed. Names are copied in so that an entry stays readable
    after the account, the role or the offer it names is renamed or gone.
    """

    __tablename__ = "faction_events"
    __table_args__ = (
        Index("ix_faction_events_faction_event", "faction_id", "event_id"),
    )

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    faction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("factions.faction_id", ondelete="CASCADE"), nullable=False
    )

    # A FactionEventKind value
    kind: Mapped[str] = mapped_column(String(40), nullable=False)

    # Who did it (None: the server itself, or an administrator)
    actor_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    actor_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # What or whom it was done to: a member, a role, an offer, a document
    target_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    target_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    # Only for the members who hold handle_members (join requests)
    restricted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )

    def __repr__(self) -> str:
        return f"<FactionEvent {self.event_id} in {self.faction_id}: {self.kind}>"
