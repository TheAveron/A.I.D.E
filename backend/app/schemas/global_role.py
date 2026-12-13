from pydantic import BaseModel, ConfigDict

from ..database import GlobalRoleName
from .base import UTCDatetime


class GlobalRoleOut(BaseModel):
    user_id: int
    username: str
    role: GlobalRoleName
    granted_at: UTCDatetime

    model_config = ConfigDict(from_attributes=True)


class GlobalRoleCategoryOut(BaseModel):
    """A category of the staff's work, and the role that holds it."""

    role: GlobalRoleName
    label: str
    description: str
    # Root: every capability, whatever `capabilities` lists
    root: bool
    capabilities: list[str]
