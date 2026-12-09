"""A faction's activity feed.

`record` never commits: an event belongs to the transaction of the action it
reports, so it exists exactly when the action does.
"""

from enum import Enum
from typing import Optional

from sqlalchemy.orm import Session

from ..database import Faction, FactionEvent, User

# The faction everybody without one belongs to: it has no activity feed.
NO_FACTION_NAME = "Sans Faction"


class FactionEventKind(str, Enum):
    # Members
    MEMBER_JOINED = "member_joined"
    MEMBER_LEFT = "member_left"
    MEMBER_KICKED = "member_kicked"
    MEMBER_ROLE_CHANGED = "member_role_changed"
    LEADERSHIP_TRANSFERRED = "leadership_transferred"
    # Join requests (only for the members who handle members)
    JOIN_REQUESTED = "join_requested"
    JOIN_REFUSED = "join_refused"
    # Roles
    ROLE_CREATED = "role_created"
    ROLE_UPDATED = "role_updated"
    ROLE_DELETED = "role_deleted"
    # The faction itself
    FACTION_CREATED = "faction_created"
    FACTION_RENAMED = "faction_renamed"
    FACTION_DESCRIPTION_CHANGED = "faction_description_changed"
    FACTION_ADMISSION_CHANGED = "faction_admission_changed"
    FACTION_APPROVED = "faction_approved"
    FACTION_UNAPPROVED = "faction_unapproved"
    # Offers
    OFFER_CREATED = "offer_created"
    OFFER_UPDATED = "offer_updated"
    OFFER_CANCELLED = "offer_cancelled"
    OFFER_CANCELLED_BY_ADMIN = "offer_cancelled_by_admin"
    OFFER_SOLD = "offer_sold"  # somebody accepted one of the faction's offers
    OFFER_BOUGHT = "offer_bought"  # the faction accepted somebody's offer
    # Documents
    DOCUMENT_CREATED = "document_created"
    DOCUMENT_UPDATED = "document_updated"
    DOCUMENT_DELETED = "document_deleted"
    DOCUMENT_RESTORED = "document_restored"


# Kinds only the members holding handle_members see
RESTRICTED_KINDS = frozenset(
    {FactionEventKind.JOIN_REQUESTED, FactionEventKind.JOIN_REFUSED}
)

MAX_PAGE = 100


def record(
    db: Session,
    faction_id: Optional[int],
    kind: FactionEventKind,
    actor: Optional[User] = None,
    target_user: Optional[User] = None,
    target_name: Optional[str] = None,
    detail: Optional[str] = None,
) -> Optional[FactionEvent]:
    """Add an event to a faction's feed ("Sans Faction" has none)."""
    if faction_id is None:
        return None
    faction = db.get(Faction, faction_id)
    if faction is None or faction.name == NO_FACTION_NAME:
        return None
    if target_name is None and target_user is not None:
        target_name = target_user.username
    event = FactionEvent(
        faction_id=faction_id,
        kind=kind.value,
        actor_user_id=actor.user_id if actor else None,
        actor_name=actor.username[:50] if actor else None,
        target_user_id=target_user.user_id if target_user else None,
        target_name=target_name[:200] if target_name else None,
        detail=detail[:300] if detail else None,
        restricted=kind in RESTRICTED_KINDS,
    )
    db.add(event)
    # Also on the faction's Discord channel, if it posts this group there
    from .discord import faction_event_recorded

    faction_event_recorded(db, event)
    return event


def list_events(
    db: Session,
    faction_id: int,
    include_restricted: bool,
    before: Optional[int] = None,
    limit: int = 50,
) -> list[FactionEvent]:
    """A faction's events, newest first; `before` = an event_id, for paging."""
    query = db.query(FactionEvent).filter(FactionEvent.faction_id == faction_id)
    if not include_restricted:
        query = query.filter(FactionEvent.restricted.is_(False))
    if before is not None:
        query = query.filter(FactionEvent.event_id < before)
    return (
        query.order_by(FactionEvent.event_id.desc()).limit(min(limit, MAX_PAGE)).all()
    )
