from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..core.csvexport import csv_response, decimal_cell, utc_cell
from ..crud import transaction as crud_transaction
from ..database import Faction, User, get_db
from ..database.clock import utcnow
from ..misc import OfferType
from ..schemas import TransactionOut

router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.get("/", response_model=list[TransactionOut], status_code=status.HTTP_200_OK)
def list_transactions(
    faction_id: Optional[int] = None,
    user_id: Optional[int] = None,
    offer_id: Optional[int] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return crud_transaction.get_transactions(
        db,
        current_user,
        faction_id=faction_id,
        user_id=user_id,
        offer_id=offer_id,
        skip=skip,
        limit=limit,
    )


TRANSACTION_CSV_HEADER = [
    "Transaction",
    "Date (UTC)",
    "Offre",
    "Type d'offre",
    "Objet",
    "Créateur",
    "Acceptant",
    "Quantité",
    "Montant",
    "Monnaie",
    "Annulée le (UTC)",
    "Motif d'annulation",
    "Adresse de livraison",
]

OFFER_TYPE_LABELS = {OfferType.BUY: "Achat", OfferType.SELL: "Vente"}


def party_name(user: Optional[User], faction: Optional[Faction]) -> str:
    """Who took part in a trade, as the site shows it."""
    if faction is not None:
        return f"{faction.name} (faction)"
    return user.username if user is not None else ""


@router.get("/export", response_class=StreamingResponse)
def export_transactions(
    faction_id: Optional[int] = None,
    user_id: Optional[int] = None,
    offer_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The transactions the list would show, all of them, as a CSV file."""
    transactions = crud_transaction.export_transactions(
        db, current_user, faction_id=faction_id, user_id=user_id, offer_id=offer_id
    )
    # Rows are built here, while the database session is open
    rows = [
        [
            t.transaction_id,
            utc_cell(t.timestamp),
            t.offer_id,
            OFFER_TYPE_LABELS.get(t.offer.offer_type, "") if t.offer else "",
            t.offer_item_description or "",
            party_name(t.offer.user, t.offer.faction) if t.offer else "",
            party_name(t.buyer_user, t.buyer_faction),
            t.quantity if t.quantity is not None else "",
            decimal_cell(t.amount),
            t.currency_name or "",
            utc_cell(t.cancelled_at),
            t.cancel_reason or "",
            t.delivery_address or "",
        ]
        for t in transactions
    ]
    filename = f"transactions_{utcnow():%Y-%m-%d}.csv"
    return csv_response(filename, TRANSACTION_CSV_HEADER, rows)
