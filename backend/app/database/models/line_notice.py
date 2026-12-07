from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..clock import utcnow
from ..database import Base


class LineNotice(Base):
    """An announcement about the state of a line (disruption, works, closure).

    A notice is *active* from `starts_at` until `ends_at` (open-ended when
    None), unless it was closed by hand (`closed_at`). A line with no active
    notice runs normally.
    """

    __tablename__ = "line_notices"
    __table_args__ = (Index("ix_line_notices_line_closed", "line_id", "closed_at"),)

    notice_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    line_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("lines.line_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line = relationship("Line", back_populates="notices", lazy="joined")

    # A LineStatus value
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    starts_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    closed_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )

    author_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    author = relationship("User", foreign_keys=[author_user_id], lazy="joined")

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
