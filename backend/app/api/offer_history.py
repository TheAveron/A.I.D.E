from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..core.csvexport import csv_response, utc_cell
from ..crud import offer_history as offer_history_crud
from ..database import User, get_db
from ..database.clock import utcnow
from ..misc import OfferAction
from ..schemas import OfferHistoryOut

router = APIRouter(prefix="/history", tags=["History"])


@router.get("", response_model=list[OfferHistoryOut])
def list_offer_histories(
    actor_user_id: Optional[int] = None,
    actor_faction_id: Optional[int] = None,
    offer_id: Optional[int] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return offer_history_crud.get_offer_histories(
        db=db,
        viewer=current_user,
        actor_user_id=actor_user_id,
        actor_faction_id=actor_faction_id,
        offer_id=offer_id,
        skip=skip,
        limit=limit,
    )


HISTORY_CSV_HEADER = [
    "Entrée",
    "Date (UTC)",
    "Offre",
    "Objet",
    "Action",
    "Auteur",
    "Notes",
]

ACTION_LABELS = {
    OfferAction.CREATED: "Création",
    OfferAction.UPDATED: "Modification",
    OfferAction.ACCEPTED: "Acceptation",
    OfferAction.CANCELLED: "Annulation",
}


@router.get("/export", response_class=StreamingResponse)
def export_offer_histories(
    actor_user_id: Optional[int] = None,
    actor_faction_id: Optional[int] = None,
    offer_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The history entries the list would show, all of them, as a CSV file."""
    entries = offer_history_crud.export_offer_histories(
        db,
        current_user,
        actor_user_id=actor_user_id,
        actor_faction_id=actor_faction_id,
        offer_id=offer_id,
    )
    # Rows are built here, while the database session is open
    rows = [
        [
            h.history_id,
            utc_cell(h.timestamp),
            h.offer_id,
            h.offer.item_description if h.offer else "",
            ACTION_LABELS.get(h.action, str(h.action)),
            (
                f"{h.actor_faction.name} (faction)"
                if h.actor_faction is not None
                else (h.actor_user.username if h.actor_user is not None else "")
            ),
            h.notes or "",
        ]
        for h in entries
    ]
    filename = f"historique_offres_{utcnow():%Y-%m-%d}.csv"
    return csv_response(filename, HISTORY_CSV_HEADER, rows)
