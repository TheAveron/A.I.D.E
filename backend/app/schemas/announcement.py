from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .base import PartialUpdate, UTCDatetime

MAX_TITLE_LENGTH = 120
MAX_CONTENT_LENGTH = 5000


def _naive_utc(value: Optional[datetime]) -> Optional[datetime]:
    """A date as the naive UTC the database stores."""
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


class AnnouncementCreate(BaseModel):
    # None: an announcement for the whole server (admins only)
    faction_id: Optional[int] = None
    title: str = Field(..., min_length=1, max_length=MAX_TITLE_LENGTH)
    content: str = Field(..., min_length=1, max_length=MAX_CONTENT_LENGTH)
    pinned: bool = False
    # A faction's announcement readable by all, sent to its followers
    is_public: bool = False
    ends_at: Optional[datetime] = None

    @field_validator("title", "content")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Must not be blank")
        return value

    @field_validator("ends_at")
    @classmethod
    def _in_the_future(cls, value: Optional[datetime]) -> Optional[datetime]:
        value = _naive_utc(value)
        if value is not None:
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            if value <= now:
                raise ValueError("The end date must be in the future")
        return value


class AnnouncementUpdate(PartialUpdate):
    non_nullable = ("title", "content", "pinned", "is_public")

    title: Optional[str] = Field(None, min_length=1, max_length=MAX_TITLE_LENGTH)
    content: Optional[str] = Field(None, min_length=1, max_length=MAX_CONTENT_LENGTH)
    pinned: Optional[bool] = None
    is_public: Optional[bool] = None
    # null: stays up until deleted
    ends_at: Optional[datetime] = None

    @field_validator("title", "content")
    @classmethod
    def _not_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Must not be blank")
        return value

    @field_validator("ends_at")
    @classmethod
    def _utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        return _naive_utc(value)


class AnnouncementOut(BaseModel):
    announcement_id: int
    faction_id: Optional[int]
    title: str
    content: str
    pinned: bool
    is_public: bool
    ends_at: Optional[UTCDatetime]
    author_user_id: Optional[int]
    author_name: Optional[str]
    created_at: UTCDatetime
    updated_at: UTCDatetime

    model_config = ConfigDict(from_attributes=True)
