from typing import Optional

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class UserPreferences(Base):
    """What an account chose for the site. A row exists once something was
    changed; without one, the theme is dark and the map shows everything.
    """

    __tablename__ = "user_preferences"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )

    # "dark" | "light" | "system"
    theme: Mapped[str] = mapped_column(
        String(10), nullable=False, default="dark", server_default="dark"
    )

    # Notifications: one setting per kind, see NotificationSetting

    # What the map shows, as the person left it (layers, kinds, factions
    # hidden): the front's own shape, kept as given. Empty: everything shown.
    map_display: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # "Ne pas utiliser ma photo Discord": no picture on the site, and the
    # cached image is deleted
    hide_discord_avatar: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
