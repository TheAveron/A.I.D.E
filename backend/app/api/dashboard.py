"""What concerns the caller, gathered in one answer for the home page.

Everything here is about the caller only: their own offers, notifications and
trains, and the join requests of their own faction when their role handles
members.
"""

from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..crud import offer as offer_crud
from ..database import JoinRequest, Notification, Offer, Train, User, get_db
from ..database.clock import utcnow
from ..misc import FactionPermission, JoinRequestStatus, OfferStatus
from ..schemas.dashboard import DashboardOffer, DashboardOut, DashboardTrain

router = APIRouter(prefix="/me", tags=["Dashboard"])

SOON_HOURS = 48
RECENT_DAYS = 7
LIST_SIZE = 10


def _can_handle_members(user: User) -> bool:
    role = user.role
    return bool(
        user.faction_id
        and role is not None
        and role.faction_id == user.faction_id
        and role.has_permission(FactionPermission.HANDLE_MEMBERS.value)
    )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    offer_crud.expire_overdue(db)
    now = utcnow()
    soon = now + timedelta(hours=SOON_HOURS)

    mine = db.query(Offer).filter(Offer.user_id == current_user.user_id)
    # Those about to expire first, then the newest
    open_offers = (
        mine.filter(Offer.status == OfferStatus.OPEN)
        .order_by(Offer.expires_at.is_(None), Offer.expires_at, Offer.offer_id.desc())
        .limit(LIST_SIZE)
        .all()
    )
    accepted = (
        mine.filter(
            Offer.status == OfferStatus.CLOSED,
            Offer.updated_at >= now - timedelta(days=RECENT_DAYS),
        )
        .order_by(Offer.updated_at.desc(), Offer.offer_id.desc())
        .limit(LIST_SIZE)
        .all()
    )

    def offer_out(offer: Offer) -> DashboardOffer:
        out = DashboardOffer.model_validate(offer)
        out.expiring_soon = (
            offer.status == OfferStatus.OPEN
            and offer.expires_at is not None
            and offer.expires_at <= soon
        )
        return out

    pending = None
    if _can_handle_members(current_user):
        pending = (
            db.query(JoinRequest)
            .filter(
                JoinRequest.faction_id == current_user.faction_id,
                JoinRequest.status == JoinRequestStatus.PENDING.value,
            )
            .count()
        )

    unread = db.query(Notification).filter(
        Notification.user_id == current_user.user_id,
        Notification.is_read.is_(False),
    )
    trains = db.query(Train).filter(
        Train.owner_user_id == current_user.user_id, Train.retired_at.is_(None)
    )

    return DashboardOut(
        soon_hours=SOON_HOURS,
        open_offers=[offer_out(o) for o in open_offers],
        accepted_offers=[offer_out(o) for o in accepted],
        pending_join_requests=pending,
        unread_notifications=unread.count(),
        notifications=unread.order_by(
            Notification.created_at.desc(), Notification.notification_id.desc()
        )
        .limit(5)
        .all(),
        train_count=trains.count(),
        trains=[
            DashboardTrain.model_validate(t)
            for t in trains.order_by(Train.train_id).limit(LIST_SIZE).all()
        ],
    )
