"""The index of stations: readable by everybody, registered by any account."""

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..crud import audit
from ..crud import station as crud
from ..crud.notification import members_with_permission, notify_many
from ..database import User, get_db
from ..misc import FactionPermission, StationDimension
from ..schemas import (PlatformCreate, PlatformOut, PlatformUpdate,
                       StationCreate, StationOut, StationTransfer,
                       StationUpdate)

router = APIRouter(prefix="/stations", tags=["Stations"])


@router.get("", response_model=list[StationOut])
def list_stations(
    q: Optional[str] = Query(None, max_length=60, description="Words in the name"),
    dimension: Optional[StationDimension] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    db: Session = Depends(get_db),
):
    return crud.list_stations(db, q, dimension, skip, limit)


@router.get("/{station_id}", response_model=StationOut)
def read_station(station_id: int, db: Session = Depends(get_db)):
    return crud.get_station(db, station_id)


@router.post("", response_model=StationOut, status_code=status.HTTP_201_CREATED)
def create_station(
    station_in: StationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return crud.create_station(db, current_user, station_in)


@router.put("/{station_id}", response_model=StationOut)
def update_station(
    station_id: int,
    station_in: StationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    station = crud.get_station(db, station_id)
    crud.check_can_manage_station(current_user, station)
    override = crud.is_station_override(current_user, station)
    old_name = station.name
    updated = crud.update_station(db, station, station_in)
    if override:
        audit.record(
            db,
            current_user,
            audit.AuditAction.STATION_CHANGED,
            "station",
            updated.station_id,
            old_name,
        )
        db.commit()
    return updated


@router.post("/{station_id}/transfer", response_model=StationOut)
def transfer_station(
    station_id: int,
    body: StationTransfer,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Give the station to a player or a faction, at once: its owner or a
    train admin. The new owner is told (a faction: its members holding
    manage_trains), and so is the old one, except whoever made the move."""
    station = crud.get_station(db, station_id)
    crud.check_can_manage_station(current_user, station)
    override = crud.is_station_override(current_user, station)
    old_user, old_faction = station.created_by_user_id, station.owner_faction_id
    new_user, new_faction = crud.transfer_station(db, current_user, station, body)

    def told(user_id: Optional[int], faction_id: Optional[int]) -> set[int]:
        if faction_id is not None:
            return set(
                members_with_permission(db, faction_id, FactionPermission.MANAGE_TRAINS)
            )
        return {user_id} if user_id is not None else set()

    by = current_user.username
    gained = told(
        new_user.user_id if new_user else None,
        new_faction.faction_id if new_faction else None,
    )
    lost = told(old_user, old_faction) - gained
    gained.discard(current_user.user_id)
    lost.discard(current_user.user_id)
    link = f"/station/{station.station_id}"
    whom = f"à la faction {new_faction.name}" if new_faction else "à un autre joueur"
    gift = f"à votre faction {new_faction.name}" if new_faction else "à vous"
    notify_many(
        db,
        sorted(gained),
        "station_transferred",
        f"La gare {station.name} a été transférée {gift} par {by}.",
        link,
    )
    notify_many(
        db,
        sorted(lost),
        "station_transferred",
        f"La gare {station.name} a été transférée {whom} par {by}.",
        link,
    )
    if override:
        recipient = new_faction.name if new_faction else new_user.username
        audit.record(
            db,
            current_user,
            audit.AuditAction.STATION_TRANSFERRED,
            "station",
            station.station_id,
            station.name,
            f"to {recipient}",
        )
    db.commit()
    db.refresh(station)
    return station


@router.delete("/{station_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_station(
    station_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    station = crud.get_station(db, station_id)
    crud.check_can_manage_station(current_user, station)
    override = crud.is_station_override(current_user, station)
    name = station.name
    crud.delete_station(db, station)
    if override:
        audit.record(
            db,
            current_user,
            audit.AuditAction.STATION_DELETED,
            "station",
            station_id,
            name,
        )
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{station_id}/platforms",
    response_model=PlatformOut,
    status_code=status.HTTP_201_CREATED,
)
def add_platform(
    station_id: int,
    platform_in: PlatformCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    station = crud.get_station(db, station_id)
    crud.check_can_manage_station(current_user, station)
    return crud.add_platform(db, station, platform_in)


@router.put("/{station_id}/platforms/{platform_id}", response_model=PlatformOut)
def update_platform(
    station_id: int,
    platform_id: int,
    platform_in: PlatformUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    station = crud.get_station(db, station_id)
    crud.check_can_manage_station(current_user, station)
    platform = crud.get_platform(db, station, platform_id)
    return crud.update_platform(db, platform, platform_in)


@router.delete(
    "/{station_id}/platforms/{platform_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_platform(
    station_id: int,
    platform_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    station = crud.get_station(db, station_id)
    crud.check_can_manage_station(current_user, station)
    platform = crud.get_platform(db, station, platform_id)
    crud.delete_platform(db, platform)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
