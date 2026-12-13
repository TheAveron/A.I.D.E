"""Announcements: server-wide ones, and each faction's own.

Server announcements are public (they are shown on the home page); a
faction's are for its members (and admins), except those it made public. Writing follows
crud/announcement.py.
"""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..crud import announcement as crud
from ..crud import audit
from ..database import User, get_db
from ..schemas import AnnouncementCreate, AnnouncementOut, AnnouncementUpdate

router = APIRouter(prefix="/announcements", tags=["Announcements"])


@router.get("", response_model=list[AnnouncementOut])
def list_server_announcements(db: Session = Depends(get_db)):
    """The announcements for the whole server that are still up, pinned first.

    The admins who manage them also get the expired ones: /announcements/all.
    """
    return crud.list_global(db)


@router.get("/all", response_model=list[AnnouncementOut])
def list_all_server_announcements(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Server announcements, expired ones too (for the admins who write them)."""
    crud.check_can_manage(current_user, None)
    return crud.list_global(db, include_expired=True)


@router.get("/faction/{faction_id}", response_model=list[AnnouncementOut])
def list_faction_announcements(
    faction_id: int,
    include_expired: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """A faction's announcements: its members and admins read them all,
    the other players its public ones.

    Those who write them can also ask for the expired ones.
    """
    if include_expired:
        crud.check_can_manage(current_user, faction_id)
    public_only = not crud.can_read_faction(current_user, faction_id)
    return crud.list_faction(db, faction_id, include_expired, public_only)


@router.post("", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED)
def create_announcement(
    body: AnnouncementCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    announcement, faction = crud.create_announcement(db, current_user, body)
    if crud.is_override(current_user, body.faction_id):
        db.flush()
        audit.record(
            db,
            current_user,
            audit.AuditAction.ANNOUNCEMENT_CHANGED,
            "announcement",
            announcement.announcement_id,
            announcement.title,
            f"Création pour {faction.name if faction else ''}",
        )
    db.commit()
    db.refresh(announcement)
    return announcement


@router.put("/{announcement_id}", response_model=AnnouncementOut)
def update_announcement(
    announcement_id: int,
    body: AnnouncementUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    announcement = crud.get_announcement(db, announcement_id)
    crud.check_can_manage(current_user, announcement.faction_id)
    old_title = announcement.title
    crud.update_announcement(db, announcement, body, current_user)
    if crud.is_override(current_user, announcement.faction_id):
        audit.record(
            db,
            current_user,
            audit.AuditAction.ANNOUNCEMENT_CHANGED,
            "announcement",
            announcement.announcement_id,
            old_title,
            f"Annonce de {announcement.faction.name}",
        )
    db.commit()
    db.refresh(announcement)
    return announcement


@router.delete("/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_announcement(
    announcement_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    announcement = crud.get_announcement(db, announcement_id)
    crud.check_can_manage(current_user, announcement.faction_id)
    if crud.is_override(current_user, announcement.faction_id):
        audit.record(
            db,
            current_user,
            audit.AuditAction.ANNOUNCEMENT_DELETED,
            "announcement",
            announcement.announcement_id,
            announcement.title,
            f"Annonce de {announcement.faction.name}",
        )
    db.delete(announcement)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
