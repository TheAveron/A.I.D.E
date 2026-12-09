from sqlalchemy import Boolean, ForeignKey, Integer, String, false, true
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class NotificationSetting(Base):
    """Where a user wants one kind of notification: on the site, and as a
    private message of the Discord bot. No row: the defaults of the kind
    (crud/notification_settings.py), on the site and not on Discord."""

    __tablename__ = "notification_settings"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    # Notification.kind ("offer_accepted", "join_request"...)
    kind: Mapped[str] = mapped_column(String(30), primary_key=True)
    site: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    discord: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
