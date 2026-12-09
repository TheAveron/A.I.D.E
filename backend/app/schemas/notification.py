from typing import Optional

from pydantic import BaseModel, ConfigDict

from .base import UTCDatetime


class NotificationOut(BaseModel):
    notification_id: int
    kind: str
    message: str
    link: Optional[str] = None
    is_read: bool
    created_at: UTCDatetime

    model_config = ConfigDict(from_attributes=True)


class UnreadCount(BaseModel):
    count: int


class NotificationSettingOut(BaseModel):
    kind: str
    label: str
    group: str
    # False: a security notice, always on the site and never on Discord
    optional: bool
    site: bool
    discord: bool


class NotificationSettingsOut(BaseModel):
    # Private messages need a linked Discord account
    discord_linked: bool
    settings: list[NotificationSettingOut]


class NotificationSettingUpdate(BaseModel):
    site: Optional[bool] = None
    discord: Optional[bool] = None
