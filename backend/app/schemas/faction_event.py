from typing import Optional

from pydantic import BaseModel, ConfigDict

from .base import UTCDatetime


class FactionEventOut(BaseModel):
    event_id: int
    kind: str
    actor_user_id: Optional[int] = None
    actor_name: Optional[str] = None
    target_user_id: Optional[int] = None
    target_name: Optional[str] = None
    detail: Optional[str] = None
    restricted: bool
    created_at: UTCDatetime

    model_config = ConfigDict(from_attributes=True)
