from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..misc import OfferType
from .base import UTCDatetime

MAX_KEYWORD_LENGTH = 100


class OfferWatchCreate(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=MAX_KEYWORD_LENGTH)
    offer_type: Optional[OfferType] = None
    currency_name: Optional[str] = Field(None, max_length=100)

    @field_validator("keyword")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Must not be blank")
        return value


class OfferWatchOut(BaseModel):
    watch_id: int
    keyword: str
    offer_type: Optional[OfferType] = None
    currency_name: Optional[str] = None
    created_at: UTCDatetime

    model_config = ConfigDict(from_attributes=True)
