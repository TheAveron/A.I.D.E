import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator

from ..misc import OfferStatus, OfferType
from .base import INT32_MAX, MAX_PRICE, PartialUpdate, UTCDatetime

# How far ahead an offer may be set to expire
MAX_EXPIRY = timedelta(days=366)


_DELIVERY_ADDRESS = re.compile(r"^[0-9]{2}(-\S.*)?$")


def _delivery_address(value: Optional[str]) -> Optional[str]:
    """A package address: a two-digit code, alone or followed by "-place"
    ("06", "06-gare"); blank means none."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > 40 or not _DELIVERY_ADDRESS.match(value):
        raise ValueError(
            "A delivery address is an address code, alone or followed by "
            "a dash and a name, like 06 or 06-gare"
        )
    return value


def _naive_utc_in_the_future(value: Optional[datetime]) -> Optional[datetime]:
    """An expiry as the naive UTC the database stores; None means "never"."""
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if value <= now:
        raise ValueError("The expiry must be in the future")
    if value - now > MAX_EXPIRY:
        raise ValueError("The expiry can't be more than a year away")
    return value


class OfferBase(BaseModel):
    offer_type: OfferType
    item_description: str
    currency_name: str
    price_per_unit: float
    quantity: int
    init_quantity: int = 0
    allowed_user_ids: Optional[list[PositiveInt]] = Field(None, max_length=200)
    allowed_faction_ids: Optional[list[PositiveInt]] = Field(None, max_length=200)


class OfferCreate(OfferBase):
    # Input-only constraints: they must not live on OfferBase, which is also
    # the base of OfferOut (a closed offer legitimately has quantity == 0).
    item_description: str = Field(..., min_length=1, max_length=255)
    price_per_unit: float = Field(..., gt=0, le=MAX_PRICE, allow_inf_nan=False)
    quantity: int = Field(..., gt=0, le=INT32_MAX)
    user_id: Optional[int] = None
    faction_id: Optional[int] = None
    # Optional: the open offer is cancelled after this moment
    expires_at: Optional[datetime] = None
    # A buy offer only: one of its author's package addresses
    delivery_address: Optional[str] = None

    _check_expiry = field_validator("expires_at")(_naive_utc_in_the_future)
    _check_address = field_validator("delivery_address")(_delivery_address)


class OfferUpdate(PartialUpdate):
    non_nullable = ("status", "price_per_unit", "quantity")

    status: Optional[OfferStatus] = None
    price_per_unit: Optional[float] = Field(
        None, gt=0, le=MAX_PRICE, allow_inf_nan=False
    )
    quantity: Optional[int] = Field(None, gt=0, le=INT32_MAX)
    allowed_user_ids: Optional[list[PositiveInt]] = Field(None, max_length=200)
    allowed_faction_ids: Optional[list[PositiveInt]] = Field(None, max_length=200)
    # null clears the expiry
    expires_at: Optional[datetime] = None
    # A buy offer only; null clears it
    delivery_address: Optional[str] = None

    _check_expiry = field_validator("expires_at")(_naive_utc_in_the_future)
    _check_address = field_validator("delivery_address")(_delivery_address)


class OfferOut(OfferBase):
    offer_id: int
    currency_id: int
    user_id: Optional[int]
    faction_id: Optional[int]
    is_private: bool = False
    expires_at: Optional[UTCDatetime] = None
    status: OfferStatus
    created_at: UTCDatetime
    updated_at: UTCDatetime
    # Who published it: shown on the market next to the item
    user_name: Optional[str] = None
    faction_name: Optional[str] = None
    delivery_address: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class OfferAccept(BaseModel):
    buyer_user_id: Optional[int] = None
    buyer_faction_id: Optional[int] = None
    quantity: Optional[int] = Field(None, gt=0, le=INT32_MAX)
    # Buying through a sell offer: one of the buyer's package addresses
    delivery_address: Optional[str] = None

    _check_address = field_validator("delivery_address")(_delivery_address)

    model_config = ConfigDict(
        json_schema_extra={"example": {"buyer_user_id": 12, "quantity": 5}}
    )


class OfferAcceptOut(BaseModel):
    offer_id: int
    transaction_id: int
    status: str
    delivery_address: Optional[str] = None
