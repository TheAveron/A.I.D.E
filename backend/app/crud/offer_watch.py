"""Offer alerts: a keyword (and optionally a type and a currency) to watch.

Matching happens when an offer is created, inside the same transaction, so a
notification exists exactly when the offer does.
"""

from datetime import timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import Currency, Offer, OfferWatch, User
from ..database.clock import utcnow
from ..schemas.offer_watch import OfferWatchCreate
from .documents import normalize
from .notification import notify

MAX_WATCHES_PER_USER = 20
# An alert speaks at most once in this time, however many offers match
NOTIFY_EVERY = timedelta(hours=1)


def normalize_text(text: str) -> str:
    """Accents, case, punctuation and spacing don't matter when matching."""
    return normalize(text, remove_numbers=False, join_with=" ")


def list_watches(db: Session, user_id: int) -> list[OfferWatch]:
    return (
        db.query(OfferWatch)
        .filter(OfferWatch.user_id == user_id)
        .order_by(OfferWatch.watch_id)
        .all()
    )


def create_watch(db: Session, user_id: int, body: OfferWatchCreate) -> OfferWatch:
    normalized = normalize_text(body.keyword)
    if not normalized:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The keyword must contain letters or digits",
        )
    currency_id: Optional[int] = None
    if body.currency_name:
        currency = (
            db.query(Currency).filter(Currency.name == body.currency_name).first()
        )
        if currency is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown currency: {body.currency_name}",
            )
        currency_id = currency.currency_id

    existing = list_watches(db, user_id)
    if len(existing) >= MAX_WATCHES_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You can have at most {MAX_WATCHES_PER_USER} alerts",
        )
    offer_type = body.offer_type.value if body.offer_type else None
    if any(
        w.keyword_normalized == normalized
        and w.offer_type == offer_type
        and w.currency_id == currency_id
        for w in existing
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have this alert",
        )

    watch = OfferWatch(
        user_id=user_id,
        keyword=body.keyword,
        keyword_normalized=normalized,
        offer_type=offer_type,
        currency_id=currency_id,
    )
    db.add(watch)
    db.flush()
    return watch


def _is_addressee(offer: Offer, user: User) -> bool:
    """Whether this user may be told about the offer."""
    if offer.user_id is not None and offer.user_id == user.user_id:
        return False  # their own
    if offer.faction_id is not None and offer.faction_id == user.faction_id:
        return False  # their own faction's
    if not offer.is_private:
        return True
    # Private: only the people it is addressed to (an admin is not told)
    if user.user_id in (offer.allowed_user_ids or ()):
        return True
    return user.faction_id is not None and user.faction_id in (
        offer.allowed_faction_ids or ()
    )


def notify_watchers(db: Session, offer: Offer) -> int:
    """Tell the users whose alerts match this new offer (the caller commits)."""
    now = utcnow()
    text = normalize_text(offer.item_description)
    candidates = (
        db.query(OfferWatch)
        .filter(
            or_(
                OfferWatch.offer_type.is_(None),
                OfferWatch.offer_type == offer.offer_type.value,
            ),
            or_(
                OfferWatch.currency_id.is_(None),
                OfferWatch.currency_id == offer.currency_id,
            ),
            or_(
                OfferWatch.last_notified_at.is_(None),
                OfferWatch.last_notified_at <= now - NOTIFY_EVERY,
            ),
        )
        .order_by(OfferWatch.watch_id)
        .all()
    )
    sent = 0
    told: set[int] = set()
    for watch in candidates:
        if watch.keyword_normalized not in text:
            continue
        user = db.get(User, watch.user_id)
        if user is None or not _is_addressee(offer, user):
            continue
        # One person with several matching alerts hears about it once
        if user.user_id in told:
            continue
        verb = "vend" if offer.offer_type.value == "SELL" else "cherche"
        notification = notify(
            db,
            user.user_id,
            "offer_watch",
            f"Alerte « {watch.keyword} » : une offre {verb} {offer.item_description}",
            "/offers",
        )
        if notification is not None:
            watch.last_notified_at = now
            told.add(user.user_id)
            sent += 1
    return sent
