from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from ..database import DiscordFeed
from .base import UTCDatetime

# A Discord id ("snowflake"): digits only, 17 to 20 of them
SNOWFLAKE = r"^\d{17,20}$"


class DiscordChannelOut(BaseModel):
    channel_id: str
    name: str
    category: Optional[str]
    can_post: bool

    model_config = ConfigDict(from_attributes=True)


class DiscordFeedOut(BaseModel):
    feed: DiscordFeed
    label: str
    channel_id: Optional[str]
    # None when the channel is unknown (deleted on Discord since)
    channel_name: Optional[str]
    enabled: bool
    updated_at: Optional[UTCDatetime]
    updated_by: Optional[str]


class DiscordFeedUpdate(BaseModel):
    channel_id: Optional[str] = Field(None, pattern=SNOWFLAKE)
    enabled: bool


class DiscordBotOut(BaseModel):
    running: bool
    guild_name: Optional[str]
    last_seen_at: Optional[UTCDatetime]


class DiscordFailureOut(BaseModel):
    outbox_id: int
    feed: str
    title: str
    attempts: int
    last_error: Optional[str]
    created_at: UTCDatetime


class DiscordSettingsOut(BaseModel):
    bot: DiscordBotOut
    feeds: list[DiscordFeedOut]
    channels: list[DiscordChannelOut]
    pending: int
    failed: int
    failures: list[DiscordFailureOut]
