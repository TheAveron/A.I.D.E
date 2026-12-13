from typing import Literal, Optional

from pydantic import BaseModel

from .base import UTCDatetime

FollowTarget = Literal["line", "station", "faction"]


class FollowOut(BaseModel):
    target: FollowTarget
    # A line's code, or the id of a station or a faction
    key: str
    name: str
    color: Optional[str] = None
    # The page of what is followed
    link: str
    created_at: UTCDatetime


class FollowState(BaseModel):
    following: bool
