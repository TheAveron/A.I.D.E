"""Following lines, stations and factions: each user their own follows.

Lines are named by their code, stations and factions by their id, as in
their own routes.
"""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..crud import follow as crud
from ..database import Follow, User, get_db
from ..schemas.follow import FollowOut, FollowState, FollowTarget

router = APIRouter(prefix="/follows", tags=["Follows"])


@router.get("", response_model=list[FollowOut])
def list_my_follows(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """What the caller follows: lines, then stations, then factions."""
    return crud.list_follows(db, current_user)


@router.get("/{target}/{key}", response_model=FollowState)
def read_follow(
    target: FollowTarget,
    key: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target_id = crud.resolve(db, target, key)
    found = (
        db.query(Follow.follow_id)
        .filter(
            Follow.user_id == current_user.user_id,
            getattr(Follow, f"{target}_id") == target_id,
        )
        .first()
    )
    return FollowState(following=found is not None)


@router.put("/{target}/{key}", response_model=FollowState)
def follow(
    target: FollowTarget,
    key: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Follow (twice changes nothing)."""
    crud.follow(db, current_user, target, crud.resolve(db, target, key))
    db.commit()
    return FollowState(following=True)


@router.delete("/{target}/{key}", status_code=status.HTTP_204_NO_CONTENT)
def unfollow(
    target: FollowTarget,
    key: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stop following (not following already: nothing to do)."""
    crud.unfollow(db, current_user, target, crud.resolve(db, target, key))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
