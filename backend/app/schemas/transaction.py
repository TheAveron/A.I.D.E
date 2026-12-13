from typing import Optional

from pydantic import BaseModel, ConfigDict

from .base import UTCDatetime


class TransactionBase(BaseModel):
    offer_id: int
    buyer_user_id: Optional[int] = None
    buyer_faction_id: Optional[int] = None
    amount: float
    currency_name: str


class TransactionCreate(TransactionBase):
    pass


class TransactionOut(TransactionBase):
    transaction_id: int
    currency_id: int
    timestamp: UTCDatetime
    quantity: Optional[int] = None
    cancelled_at: Optional[UTCDatetime] = None
    cancel_reason: Optional[str] = None
    delivery_address: Optional[str] = None
    # The offer it came from: what was traded, and by whom it was offered
    offer_item_description: Optional[str] = None
    offer_user_id: Optional[int] = None
    offer_faction_id: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)
