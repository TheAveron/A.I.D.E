"""Site accounts linked to a Discord account (OAuth2, scope "identify").

Nothing else of Discord is kept (the profile picture's hash aside): no
Discord token, no e-mail. A link is only
made by its owner, logged in with their password (api/discord_auth.py).
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..clock import utcnow
from ..database import Base


class DiscordAccount(Base):
    __tablename__ = "discord_accounts"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    # One site account per Discord account
    discord_id: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    # As Discord showed it at the last login (it can change on Discord)
    discord_username: Mapped[str] = mapped_column(String(100), nullable=False)
    # The hash of the Discord profile picture, None for Discord's default one.
    # Read at each login or link and when the player uses the bot; the image
    # itself is downloaded and served by the site (crud/discord_avatar.py).
    discord_avatar: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    linked_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class DiscordAuthCode(Base):
    """A one-time code, the bridge between Discord's redirect and the site.

    After a login with Discord, the browser gets this code (in the fragment
    of the address, never sent to a server or in a Referer) and trades it
    for a session. Only its hash is stored; it lasts a minute, once.
    """

    __tablename__ = "discord_auth_codes"

    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
