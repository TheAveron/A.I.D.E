from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from pydantic import (BaseModel, ConfigDict, Field, field_validator,
                      model_validator)

from .base import PartialUpdate, UTCDatetime

MAX_TITLE = 100
MAX_DESCRIPTION = 4000
MAX_PLACE = 100
# How long an event may last, and how far ahead it may be planned
MAX_LENGTH = timedelta(days=31)
MAX_AHEAD = timedelta(days=366)
COORDINATE = 30_000_000

Dimension = Literal["overworld", "nether", "end"]


def _naive_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _strip(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    return value or None


class _EventFields(BaseModel):
    title: str = Field(..., min_length=1, max_length=MAX_TITLE)
    description: Optional[str] = Field(None, max_length=MAX_DESCRIPTION)
    starts_at: datetime
    ends_at: datetime
    place: Optional[str] = Field(None, max_length=MAX_PLACE)
    dimension: Optional[Dimension] = None
    x: Optional[int] = Field(None, ge=-COORDINATE, le=COORDINATE)
    z: Optional[int] = Field(None, ge=-COORDINATE, le=COORDINATE)


def check_event(
    starts_at: datetime,
    ends_at: datetime,
    x: Optional[int],
    z: Optional[int],
    new: bool,
) -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if new and starts_at <= now:
        raise ValueError("The event must start in the future")
    if starts_at - now > MAX_AHEAD:
        raise ValueError("The event can't start more than a year from now")
    if ends_at <= starts_at:
        raise ValueError("The event must end after it starts")
    if ends_at - starts_at > MAX_LENGTH:
        raise ValueError("An event can't last more than 31 days")
    if (x is None) != (z is None):
        raise ValueError("Give both coordinates of the place, or none")


class ServerEventCreate(_EventFields):
    # None: an event of the whole server (admins only)
    faction_id: Optional[int] = None

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Must not be blank")
        return value

    @field_validator("description", "place")
    @classmethod
    def _optional_text(cls, value: Optional[str]) -> Optional[str]:
        return _strip(value)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return _naive_utc(value)

    @model_validator(mode="after")
    def _coherent(self) -> "ServerEventCreate":
        check_event(self.starts_at, self.ends_at, self.x, self.z, new=True)
        return self


class ServerEventUpdate(PartialUpdate):
    non_nullable = ("title", "starts_at", "ends_at")

    title: Optional[str] = Field(None, min_length=1, max_length=MAX_TITLE)
    description: Optional[str] = Field(None, max_length=MAX_DESCRIPTION)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    place: Optional[str] = Field(None, max_length=MAX_PLACE)
    dimension: Optional[Dimension] = None
    x: Optional[int] = Field(None, ge=-COORDINATE, le=COORDINATE)
    z: Optional[int] = Field(None, ge=-COORDINATE, le=COORDINATE)

    @field_validator("title")
    @classmethod
    def _title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Must not be blank")
        return value

    @field_validator("description", "place")
    @classmethod
    def _optional_text(cls, value: Optional[str]) -> Optional[str]:
        return _strip(value)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        return _naive_utc(value)


class ServerEventOut(BaseModel):
    event_id: int
    faction_id: Optional[int]
    faction_name: Optional[str]
    title: str
    description: Optional[str]
    starts_at: UTCDatetime
    ends_at: UTCDatetime
    place: Optional[str]
    dimension: Optional[str]
    x: Optional[int]
    z: Optional[int]
    author_user_id: Optional[int]
    author_name: Optional[str]
    cancelled_at: Optional[UTCDatetime]
    created_at: UTCDatetime
    # Whether the caller may change or cancel it
    can_manage: bool = False

    model_config = ConfigDict(from_attributes=True)
