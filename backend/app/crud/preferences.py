"""An account's preferences (theme, map). Notifications: notification_settings.py."""

from sqlalchemy.orm import Session

from ..database import UserPreferences

THEMES = ("system", "dark", "light")


def get_preferences(db: Session, user_id: int) -> UserPreferences:
    """The account's preferences; an unsaved default when it has none yet."""
    row = db.get(UserPreferences, user_id)
    if row is None:
        row = UserPreferences(
            user_id=user_id,
            theme="dark",
            hide_discord_avatar=False,
        )
    return row


def save_preferences(db: Session, user_id: int, changes: dict) -> UserPreferences:
    """Create or update the row (the caller commits)."""
    row = db.get(UserPreferences, user_id)
    if row is None:
        row = UserPreferences(
            user_id=user_id,
            theme="dark",
            hide_discord_avatar=False,
        )
        db.add(row)
    for name, value in changes.items():
        setattr(row, name, value)
    return row
