from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..misc import LineStatus
from .base import PartialUpdate, UTCDatetime

MAX_NOTICE_LENGTH = 1000


def _naive_utc(value: Optional[datetime]) -> Optional[datetime]:
    """The database stores naive UTC datetimes."""
    if value is not None and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _clean_message(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("The message cannot be empty")
    return value


class LineNoticeCreate(BaseModel):
    status: LineStatus
    message: str = Field(..., max_length=MAX_NOTICE_LENGTH)
    # Defaults to now
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None

    _message = field_validator("message")(_clean_message)
    _dates = field_validator("starts_at", "ends_at")(_naive_utc)


class LineNoticeUpdate(PartialUpdate):
    non_nullable = ("status", "message", "starts_at")

    status: Optional[LineStatus] = None
    message: Optional[str] = Field(None, max_length=MAX_NOTICE_LENGTH)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None

    @field_validator("message")
    @classmethod
    def _message(cls, value: Optional[str]) -> Optional[str]:
        return _clean_message(value) if value is not None else value

    _dates = field_validator("starts_at", "ends_at")(_naive_utc)


class LineNoticeOut(BaseModel):
    notice_id: int
    line_code: str
    line_name: Optional[str] = None
    line_color: Optional[str] = None
    status: LineStatus
    message: str
    starts_at: UTCDatetime
    ends_at: Optional[UTCDatetime] = None
    closed_at: Optional[UTCDatetime] = None
    author_name: Optional[str] = None
    created_at: UTCDatetime
    # True while the notice applies to the line (started, not over, not closed)
    active: bool

    model_config = ConfigDict(from_attributes=True)
