import re
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .base import MAX_DESCRIPTION_LENGTH, PartialUpdate, UTCDatetime

COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class FactionBase(BaseModel):
    name: str = Field(..., max_length=100)
    description: Optional[str] = None


class FactionCreate(FactionBase):
    description: Optional[str] = Field(None, max_length=MAX_DESCRIPTION_LENGTH)


class FactionOut(FactionBase):
    faction_id: int
    created_at: UTCDatetime
    is_approved: bool
    requires_approval: bool
    deleted_at: Optional[UTCDatetime] = None
    color: Optional[str] = None
    emblem_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class FactionApprovalOut(BaseModel):
    """Body of GET /factions/{faction_id}/approval (members and admins)."""

    # "approved"; "pending": never approved yet; "suspended": the staff
    # withdrew its approval
    state: str
    note: Optional[str] = None
    since: Optional[UTCDatetime] = None


class LeadershipTransfer(BaseModel):
    """Body of POST /factions/transfer/{faction_id}."""

    user_id: int


class FactionUpdate(PartialUpdate):
    non_nullable = ("name", "is_approved", "requires_approval")

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=MAX_DESCRIPTION_LENGTH)
    is_approved: Optional[bool] = None
    # Admins only, with is_approved=false: why the approval is withdrawn,
    # shown to the faction's members (not stored on the faction itself)
    approval_note: Optional[str] = Field(None, max_length=300)
    requires_approval: Optional[bool] = None
    # null or "" clears it
    color: Optional[str] = None

    @field_validator("color")
    @classmethod
    def _color(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        if not COLOR_RE.match(value):
            raise ValueError("The color must look like #1a2b3c")
        return value.lower()
