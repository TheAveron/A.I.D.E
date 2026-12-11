import re
from typing import Literal, Optional

from pydantic import (BaseModel, ConfigDict, Field, field_validator,
                      model_validator)

from .base import UTCDatetime

CODE_PATTERN = re.compile(r"^[0-9]{2}$")


def _strip(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    return value or None


class AddressCodeWrite(BaseModel):
    """An admin entering or rewriting a code: it points at exactly one of a
    territory, a project (city marker), a faction or a free holder name."""

    code: Optional[str] = None
    territory_id: Optional[int] = None
    marker_id: Optional[int] = None
    faction_id: Optional[int] = None
    holder_name: Optional[str] = Field(None, max_length=100)
    note: Optional[str] = Field(None, max_length=200)
    # Only on a change; a new code is never retired
    retired: Optional[bool] = None

    _holder = field_validator("holder_name", "note")(_strip)

    @field_validator("code")
    @classmethod
    def _code(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not CODE_PATTERN.match(value):
            raise ValueError("An address code is two digits, like 06")
        return value

    @model_validator(mode="after")
    def _one_target(self):
        targets = [
            self.territory_id,
            self.marker_id,
            self.faction_id,
            self.holder_name,
        ]
        if sum(t is not None for t in targets) != 1:
            raise ValueError(
                "Give exactly one of a territory, a project, a faction "
                "or a holder name"
            )
        return self


class AddressCodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code_id: int
    code: str
    holder: Optional[str] = None
    place_kind: Optional[Literal["territory", "project"]] = None
    place_label: Optional[str] = None
    place_lost: bool = False
    map_name: Optional[str] = None
    territory_id: Optional[int] = None
    marker_id: Optional[int] = None
    faction_id: Optional[int] = None
    owner_faction_id: Optional[int] = None
    owner_user_id: Optional[int] = None
    holder_name: Optional[str] = None
    note: Optional[str] = None
    retired_at: Optional[UTCDatetime] = None
    updated_at: UTCDatetime


class AddressCodeRequestCreate(BaseModel):
    territory_id: Optional[int] = None
    marker_id: Optional[int] = None
    message: Optional[str] = Field(None, max_length=300)

    _message = field_validator("message")(_strip)

    @model_validator(mode="after")
    def _one_place(self):
        if (self.territory_id is None) == (self.marker_id is None):
            raise ValueError("Give either a territory or a project")
        return self


class AddressCodeRefusal(BaseModel):
    reason: Optional[str] = Field(None, max_length=300)

    _reason = field_validator("reason")(_strip)


class AddressCodeRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    request_id: int
    territory_id: Optional[int] = None
    marker_id: Optional[int] = None
    place_kind: Literal["territory", "project"]
    place_label: Optional[str] = None
    map_name: Optional[str] = None
    holder: Optional[str] = None
    requested_by_name: Optional[str] = None
    message: Optional[str] = None
    status: str
    reason: Optional[str] = None
    code_value: Optional[str] = None
    created_at: UTCDatetime
    decided_at: Optional[UTCDatetime] = None


class AddressCodePlace(BaseModel):
    kind: Literal["territory", "project"]
    id: int
    label: str
    holder: Optional[str] = None
    map_name: str
