"""Events of the server and of the factions.

Who may write what (as for announcements, crud/announcement.py):
- an event of the whole server: admins;
- one organised by a faction: its leader, a member whose role holds
  `manage_announcements`, and admins (who are then audited).

Every event is public. Cancelling keeps it listed, crossed out.
"""

from datetime import timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..database import Faction, ServerEvent, User
from ..database.clock import utcnow
from ..schemas.server_event import (ServerEventCreate, ServerEventUpdate,
                                    check_event)
from . import discord, follow
from .announcement import can_manage, check_can_manage  # noqa: F401
from .notification import notify_many

# Past events listed under the coming ones
PAST_SHOWN = timedelta(days=30)
MAX_LISTED = 200


def get_event(db: Session, event_id: int) -> ServerEvent:
    event = db.get(ServerEvent, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


def list_events(db: Session) -> list[ServerEvent]:
    """Coming and running events, then those of the last 30 days."""
    return (
        db.query(ServerEvent)
        .filter(ServerEvent.ends_at > utcnow() - PAST_SHOWN)
        .order_by(ServerEvent.starts_at, ServerEvent.event_id)
        .limit(MAX_LISTED)
        .all()
    )


def may_manage(user: Optional[User], event: ServerEvent) -> bool:
    return user is not None and can_manage(user, event.faction_id)


def _recipients(db: Session, faction: Optional[Faction], author: User) -> list[int]:
    query = db.query(User.user_id).filter(User.user_id != author.user_id)
    if faction is not None:
        query = query.filter(User.faction_id == faction.faction_id)
    return [user_id for (user_id,) in query]


def create_event(
    db: Session, author: User, body: ServerEventCreate
) -> tuple[ServerEvent, Optional[Faction]]:
    """Add the event, tell who it concerns, announce it on Discord (the
    caller commits)."""
    faction = None
    if body.faction_id is not None:
        faction = db.get(Faction, body.faction_id)
        if faction is None or faction.deleted_at is not None:
            raise HTTPException(status_code=404, detail="Faction not found")
    check_can_manage(author, body.faction_id)
    event = ServerEvent(
        **body.model_dump(),
        author_user_id=author.user_id,
    )
    db.add(event)
    db.flush()
    who = f"{faction.name} organise" if faction else "Événement du serveur :"
    notify_many(
        db,
        _recipients(db, faction, author),
        "event",
        f"{who} « {event.title} »",
        f"/evenements#evenement-{event.event_id}",
    )
    if faction is not None:
        follow.event_published(db, faction, event, author)
    discord.event_published(db, event, author)
    return event, faction


def update_event(db: Session, event: ServerEvent, body: ServerEventUpdate) -> None:
    if event.cancelled_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This event is cancelled"
        )
    if event.ends_at <= utcnow():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This event is over"
        )
    changes = body.model_dump(exclude_unset=True)
    starts_at = changes.get("starts_at", event.starts_at)
    ends_at = changes.get("ends_at", event.ends_at)
    x = changes.get("x", event.x)
    z = changes.get("z", event.z)
    try:
        check_event(
            starts_at,
            ends_at,
            x,
            z,
            new="starts_at" in changes and starts_at != event.starts_at,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
    if "starts_at" in changes and changes["starts_at"] != event.starts_at:
        event.reminded_at = None  # moved: reminded again
    for field, value in changes.items():
        setattr(event, field, value)


def cancel_event(db: Session, event: ServerEvent) -> None:
    if event.cancelled_at is None:
        event.cancelled_at = utcnow()
        discord.event_cancelled(db, event)
