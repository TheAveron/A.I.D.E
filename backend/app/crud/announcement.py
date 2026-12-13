"""Server-wide and faction announcements.

Who may write what:
- an announcement for the whole server: admins;
- one for a faction: its leader ("Chef"), a member whose role holds
  `manage_announcements`, and admins (who are then audited, like any staff
  action on something that belongs to somebody else).
"""

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..core.permissions import Capability, can
from ..database import Announcement, Faction, User
from ..database.clock import utcnow
from ..misc import is_faction_announcer
from ..schemas import AnnouncementCreate, AnnouncementUpdate
from . import discord, follow
from .notification import notify_many

# What the home page and a faction page show at most
MAX_LISTED = 50


def _forbid(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def can_manage(user: User, faction_id: Optional[int]) -> bool:
    if can(user, Capability.MANAGE_ANNOUNCEMENTS):
        return True
    return faction_id is not None and is_faction_announcer(user, faction_id)


def is_override(user: User, faction_id: Optional[int]) -> bool:
    """An admin acting on the announcements of a faction they don't write for."""
    return (
        faction_id is not None
        and can(user, Capability.MANAGE_ANNOUNCEMENTS)
        and not is_faction_announcer(user, faction_id)
    )


def check_can_manage(user: User, faction_id: Optional[int]) -> None:
    if can_manage(user, faction_id):
        return
    if faction_id is None:
        raise _forbid("Only admins can write server announcements")
    raise _forbid("You can't manage the announcements of this faction")


def can_read_faction(user: User, faction_id: int) -> bool:
    return can(user, Capability.MANAGE_ANNOUNCEMENTS) or user.faction_id == faction_id


def get_announcement(db: Session, announcement_id: int) -> Announcement:
    announcement = db.get(Announcement, announcement_id)
    if announcement is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    return announcement


def _list(db: Session, scope, include_expired: bool) -> list[Announcement]:
    query = db.query(Announcement).filter(scope)
    if not include_expired:
        query = query.filter(
            or_(Announcement.ends_at.is_(None), Announcement.ends_at > utcnow())
        )
    return (
        query.order_by(
            Announcement.pinned.desc(),
            Announcement.created_at.desc(),
            Announcement.announcement_id.desc(),
        )
        .limit(MAX_LISTED)
        .all()
    )


def list_global(db: Session, include_expired: bool = False) -> list[Announcement]:
    return _list(db, Announcement.faction_id.is_(None), include_expired)


def list_faction(
    db: Session,
    faction_id: int,
    include_expired: bool = False,
    public_only: bool = False,
) -> list[Announcement]:
    scope = Announcement.faction_id == faction_id
    if public_only:
        scope = scope & Announcement.is_public.is_(True)
    return _list(db, scope, include_expired)


def create_announcement(
    db: Session, author: User, body: AnnouncementCreate
) -> tuple[Announcement, Optional[Faction]]:
    """Add the announcement and tell who it concerns (the caller commits)."""
    faction = None
    if body.faction_id is not None:
        faction = db.get(Faction, body.faction_id)
        if faction is None or faction.deleted_at is not None:
            raise HTTPException(status_code=404, detail="Faction not found")
    check_can_manage(author, body.faction_id)

    announcement = Announcement(
        faction_id=body.faction_id,
        title=body.title,
        content=body.content,
        pinned=body.pinned,
        is_public=body.is_public if faction is not None else False,
        ends_at=body.ends_at,
        author_user_id=author.user_id,
    )
    db.add(announcement)

    if faction is None:
        # Everybody but the author
        recipients = [
            user_id
            for (user_id,) in db.query(User.user_id).filter(
                User.user_id != author.user_id
            )
        ]
        notify_many(
            db,
            recipients,
            "server_announcement",
            f"Annonce du serveur : {body.title}",
            "/",
        )
    else:
        recipients = [
            user_id
            for (user_id,) in db.query(User.user_id).filter(
                User.faction_id == faction.faction_id,
                User.user_id != author.user_id,
            )
        ]
        notify_many(
            db,
            recipients,
            "faction_announcement",
            f"Annonce de {faction.name} : {body.title}",
            f"/faction/{faction.faction_id}",
        )
        if announcement.is_public:
            follow.announcement_published(db, faction, announcement, author)
    discord.announcement_published(db, announcement, author)
    return announcement, faction


def update_announcement(
    db: Session, announcement: Announcement, body: AnnouncementUpdate, author: User
) -> Announcement:
    """Change it; a faction's announcement made public is then sent to
    the faction's followers (the caller commits)."""
    was_public = announcement.is_public
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "is_public" and announcement.faction_id is None:
            continue
        setattr(announcement, field, value)
    if announcement.is_public and not was_public:
        follow.announcement_published(db, announcement.faction, announcement, author)
    return announcement
