"""Events of the server and of the factions: public to read, written as
crud/server_event.py says."""

from typing import Optional

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ..core import get_current_user, get_optional_user
from ..crud import audit
from ..crud import server_event as crud
from ..crud.announcement import is_override
from ..database import ServerEvent, User, get_db
from ..schemas.server_event import (ServerEventCreate, ServerEventOut,
                                    ServerEventUpdate)

router = APIRouter(prefix="/events", tags=["Events"])


def _out(event: ServerEvent, viewer: Optional[User]) -> ServerEventOut:
    out = ServerEventOut.model_validate(event)
    out.can_manage = crud.may_manage(viewer, event)
    return out


def _audit(db: Session, user: User, event: ServerEvent, detail: str) -> None:
    if is_override(user, event.faction_id):
        audit.record(
            db,
            user,
            audit.AuditAction.EVENT_CHANGED,
            "event",
            event.event_id,
            event.title,
            detail,
        )


@router.get("", response_model=list[ServerEventOut])
def list_events(
    db: Session = Depends(get_db),
    viewer: Optional[User] = Depends(get_optional_user),
):
    """Coming events, then those of the last 30 days."""
    return [_out(e, viewer) for e in crud.list_events(db)]


@router.get("/{event_id}", response_model=ServerEventOut)
def read_event(
    event_id: int,
    db: Session = Depends(get_db),
    viewer: Optional[User] = Depends(get_optional_user),
):
    return _out(crud.get_event(db, event_id), viewer)


@router.post("", response_model=ServerEventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    body: ServerEventCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    event, faction = crud.create_event(db, current_user, body)
    where = f" pour {faction.name}" if faction else ""
    _audit(db, current_user, event, f"Création{where}")
    db.commit()
    db.refresh(event)
    return _out(event, current_user)


@router.put("/{event_id}", response_model=ServerEventOut)
def update_event(
    event_id: int,
    body: ServerEventUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    event = crud.get_event(db, event_id)
    crud.check_can_manage(current_user, event.faction_id)
    crud.update_event(db, event, body)
    _audit(db, current_user, event, "Modification")
    db.commit()
    db.refresh(event)
    return _out(event, current_user)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_event(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cancel: the event stays listed, crossed out; Discord is told."""
    event = crud.get_event(db, event_id)
    crud.check_can_manage(current_user, event.faction_id)
    crud.cancel_event(db, event)
    _audit(db, current_user, event, "Annulation")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
