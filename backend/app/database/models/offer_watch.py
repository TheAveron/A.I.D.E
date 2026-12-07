from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..clock import utcnow
from ..database import Base


class OfferWatch(Base):
    """An alert: tell this user when an offer matching a keyword is published."""

    __tablename__ = "offer_watches"

    watch_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # As typed (shown back to the user) and as compared: crud/documents.normalize
    keyword: Mapped[str] = mapped_column(String(100), nullable=False)
    keyword_normalized: Mapped[str] = mapped_column(String(100), nullable=False)

    # BUY or SELL; None: both
    offer_type: Mapped[Optional[str]] = mapped_column(String(4), nullable=True)
    # None: any currency
    currency_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("currencies.currency_id", ondelete="CASCADE"), nullable=True
    )
    currency = relationship("Currency", lazy="joined")

    # At most one notification per alert and per hour
    last_notified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )

    @property
    def currency_name(self) -> Optional[str]:
        return self.currency.name if self.currency else None
