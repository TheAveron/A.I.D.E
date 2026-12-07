from typing import Optional

from pydantic import BaseModel, ConfigDict

from .base import UTCDatetime
from .notification import NotificationOut
from .offer import OfferType


class DashboardOffer(BaseModel):
    offer_id: int
    offer_type: OfferType
    item_description: str
    quantity: int
    price_per_unit: float
    currency_name: Optional[str] = None
    expires_at: Optional[UTCDatetime] = None
    updated_at: UTCDatetime
    # Open and expiring within DashboardOut.soon_hours
    expiring_soon: bool = False

    model_config = ConfigDict(from_attributes=True)


class DashboardTrain(BaseModel):
    train_id: int
    display_name: str

    model_config = ConfigDict(from_attributes=True)


class DashboardOut(BaseModel):
    soon_hours: int
    open_offers: list[DashboardOffer]
    accepted_offers: list[DashboardOffer]
    # None: the caller can't handle members, so the number is not theirs to see
    pending_join_requests: Optional[int] = None
    unread_notifications: int
    notifications: list[NotificationOut]
    train_count: int
    trains: list[DashboardTrain]
