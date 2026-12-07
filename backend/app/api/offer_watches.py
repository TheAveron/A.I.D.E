"""A user's own offer alerts: nobody reads or changes anybody else's."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..crud import offer_watch as crud
from ..database import OfferWatch, User, get_db
from ..schemas.offer_watch import OfferWatchCreate, OfferWatchOut

router = APIRouter(prefix="/offer_watches", tags=["Offer alerts"])


@router.get("", response_model=list[OfferWatchOut])
def list_my_watches(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return crud.list_watches(db, current_user.user_id)


@router.post("", response_model=OfferWatchOut, status_code=status.HTTP_201_CREATED)
def create_watch(
    body: OfferWatchCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    watch = crud.create_watch(db, current_user.user_id, body)
    db.commit()
    db.refresh(watch)
    return watch


@router.delete("/{watch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watch(
    watch_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    watch = db.get(OfferWatch, watch_id)
    if watch is None or watch.user_id != current_user.user_id:
        # Somebody else's alert doesn't exist for the caller
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found"
        )
    db.delete(watch)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
