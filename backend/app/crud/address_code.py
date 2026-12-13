"""The package address registry: every territory or project (city marker)
that receives packages of the Create mod gets a two-digit code, the prefix
of all its addresses ("06-*").

- anybody can read the registry;
- admins write it: codes entered by hand (the ones given before the site
  kept them), changed, retired (still reserved) or freed (deleted);
- a player asks for a code for their own territory or project, a member
  holding manage_territory for their faction's; an admin accepting the
  request gives the smallest code that never had a row (a retired code stays
  reserved until an admin frees it).
"""

import re
import unicodedata
from typing import Optional, Union

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import (AddressCode, AddressCodeRequest, Faction, MapMarker,
                        MapTerritory, User)
from ..database.clock import utcnow
from ..misc import CURRENT_MAPS, JoinRequestStatus, MarkerKind
from ..schemas.address_code import AddressCodeWrite
from .map_overlay import holds_manage_territory

FIRST_AUTOMATIC = 1
LAST_CODE = 99

Place = Union[MapTerritory, MapMarker]


def _error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def format_code(number: int) -> str:
    return f"{number:02d}"


# ---- the registry ----


def list_codes(db: Session, include_retired: bool = False) -> list[AddressCode]:
    query = db.query(AddressCode)
    if not include_retired:
        query = query.filter(AddressCode.retired_at.is_(None))
    return query.order_by(AddressCode.code).all()


def get_code(db: Session, code_id: int) -> AddressCode:
    entry = db.get(AddressCode, code_id)
    if not entry:
        raise _error(status.HTTP_404_NOT_FOUND, "Address code not found")
    return entry


def next_free_code(db: Session) -> str:
    """The smallest code from 01 that no row holds (retired ones included)."""
    taken = {code for (code,) in db.query(AddressCode.code)}
    for number in range(FIRST_AUTOMATIC, LAST_CODE + 1):
        code = format_code(number)
        if code not in taken:
            return code
    raise _error(status.HTTP_409_CONFLICT, "Every address code is taken")


def _territory(db: Session, territory_id: int) -> MapTerritory:
    territory = db.get(MapTerritory, territory_id)
    if not territory:
        raise _error(status.HTTP_404_NOT_FOUND, "Territory not found")
    return territory


def _project(db: Session, marker_id: int) -> MapMarker:
    marker = db.get(MapMarker, marker_id)
    if not marker:
        raise _error(status.HTTP_404_NOT_FOUND, "Project not found")
    if marker.kind != MarkerKind.CITY.value:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Only a town or project marker can get an address code",
        )
    return marker


def _check_place_free(db: Session, place: Place, but: Optional[int] = None) -> None:
    column = (
        AddressCode.territory_id
        if isinstance(place, MapTerritory)
        else AddressCode.marker_id
    )
    place_id = (
        place.territory_id if isinstance(place, MapTerritory) else place.marker_id
    )
    query = db.query(AddressCode).filter(
        column == place_id, AddressCode.retired_at.is_(None)
    )
    if but is not None:
        query = query.filter(AddressCode.code_id != but)
    if query.first():
        raise _error(status.HTTP_409_CONFLICT, "This place already has an address code")


def _snapshot(entry: AddressCode) -> None:
    """Keep whose and where it is, for when the place or faction is gone."""
    place = entry.territory or entry.marker
    if place is not None:
        entry.place_name = (
            place.name if isinstance(place, MapTerritory) else place.label
        )
        entry.holder_name = place.owner_name or entry.holder_name
    elif entry.faction is not None:
        entry.holder_name = entry.faction.name


def _point(
    db: Session, entry: AddressCode, data: AddressCodeWrite, check_free: bool = True
) -> None:
    """Point `entry` at what `data` names (exactly one of them)."""
    entry.territory_id = entry.marker_id = entry.faction_id = None
    entry.territory = entry.marker = entry.faction = None
    entry.place_name = None
    entry.holder_name = None
    if data.territory_id is not None:
        territory = _territory(db, data.territory_id)
        if check_free:
            _check_place_free(db, territory, but=entry.code_id)
        entry.territory = territory
        entry.territory_id = territory.territory_id
    elif data.marker_id is not None:
        marker = _project(db, data.marker_id)
        if check_free:
            _check_place_free(db, marker, but=entry.code_id)
        entry.marker = marker
        entry.marker_id = marker.marker_id
    elif data.faction_id is not None:
        faction = db.get(Faction, data.faction_id)
        if not faction or faction.deleted_at is not None:
            raise _error(status.HTTP_404_NOT_FOUND, "Faction not found")
        entry.faction = faction
        entry.faction_id = faction.faction_id
    else:
        entry.holder_name = data.holder_name
    _snapshot(entry)


def _code_taken() -> HTTPException:
    return _error(status.HTTP_409_CONFLICT, "This address code is already taken")


def _flush(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _code_taken()


def create_code(db: Session, data: AddressCodeWrite) -> AddressCode:
    if data.code is None:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "The code is required")
    if db.query(AddressCode).filter(AddressCode.code == data.code).first():
        raise _code_taken()
    entry = AddressCode(code=data.code, note=data.note)
    _point(db, entry, data)
    db.add(entry)
    _flush(db)
    return entry


def update_code(db: Session, entry: AddressCode, data: AddressCodeWrite) -> None:
    """Rewrite a code entirely: number, target, note, retired or not."""
    if data.code is not None and data.code != entry.code:
        taken = db.query(AddressCode).filter(AddressCode.code == data.code).first()
        if taken:
            raise _code_taken()
        entry.code = data.code
    entry.note = data.note
    if data.retired is not None:
        if data.retired and entry.retired_at is None:
            entry.retired_at = utcnow()
        elif not data.retired:
            entry.retired_at = None
    # A retired code keeps pointing at its place, as a record, without
    # blocking a new code for it
    _point(db, entry, data, check_free=entry.retired_at is None)
    _flush(db)


def describe(entry: AddressCode) -> str:
    holder = entry.holder or "?"
    place = entry.place_label
    return f"{holder} ({place})" if place else holder


def places(db: Session) -> list[dict]:
    """Every territory and project of the current maps, for an admin
    picking what a code points at."""
    territories = (
        db.query(MapTerritory)
        .filter(MapTerritory.map_name.in_(CURRENT_MAPS))
        .order_by(MapTerritory.name)
    )
    projects = (
        db.query(MapMarker)
        .filter(
            MapMarker.map_name.in_(CURRENT_MAPS),
            MapMarker.kind == MarkerKind.CITY.value,
        )
        .order_by(MapMarker.label)
    )
    result = [
        {
            "kind": "territory",
            "id": t.territory_id,
            "label": t.name,
            "holder": t.owner_name,
            "map_name": t.map_name,
        }
        for t in territories
        if t.faction is None or t.faction.deleted_at is None
    ]
    result += [
        {
            "kind": "project",
            "id": m.marker_id,
            "label": m.label,
            "holder": m.owner_name,
            "map_name": m.map_name,
        }
        for m in projects
        if m.faction is None or m.faction.deleted_at is None
    ]
    return result


# ---- reading (the registry page and the bot's /adresse) ----

_ADDRESS = re.compile(r"^\s*(\d{2})(?:\s*-.*)?$")
_DIMENSIONS = {"OAOS_zoom": "overworld", "NAOS_zoom": "nether", "EAOS_zoom": "end"}


def code_of_address(text: str) -> Optional[str]:
    """The code a search is about: "06", "06-mairie" or "06-*" give "06";
    anything else is None (a name). Same rule as utils/addresscodes.ts."""
    found = _ADDRESS.match(text)
    return found.group(1) if found else None


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def matches(entry: AddressCode, text: str) -> bool:
    """Part of its holder, place or note (case and accents ignored)."""
    wanted = _fold(text.strip())
    if not wanted:
        return False
    return any(
        wanted in _fold(value)
        for value in (entry.holder, entry.place_label, entry.note)
        if value
    )


def map_position(entry: AddressCode) -> Optional[tuple[str, int, int]]:
    """(dimension, x, z) of its territory (the middle of its outline) or
    project, if it still exists on a current map."""
    dimension = _DIMENSIONS.get(entry.map_name or "")
    if dimension is None:
        return None
    if entry.marker is not None:
        return dimension, entry.marker.x, entry.marker.z
    points = entry.territory.points if entry.territory is not None else []
    if not points:
        return None
    xs = [p[0] for p in points]
    zs = [p[1] for p in points]
    return dimension, round((min(xs) + max(xs)) / 2), round((min(zs) + max(zs)) / 2)


# ---- delivery addresses (market) ----


def codes_of(
    db: Session, user_id: Optional[int] = None, faction_id: Optional[int] = None
) -> list[AddressCode]:
    """The codes in use held by a player (their own territories and projects)
    or by a faction (its places, or the faction itself)."""
    if user_id is None and faction_id is None:
        return []
    return [
        entry
        for entry in list_codes(db)
        if (user_id is not None and entry.owner_user_id == user_id)
        or (faction_id is not None and entry.owner_faction_id == faction_id)
    ]


def check_delivery_address(
    db: Session,
    address: Optional[str],
    user_id: Optional[int] = None,
    faction_id: Optional[int] = None,
) -> Optional[str]:
    """`address` ("06" or "06-gare", already checked for its shape) if its
    code belongs to the player or the faction receiving the goods."""
    if address is None:
        return None
    code = code_of_address(address)
    if code is None or code not in {
        entry.code for entry in codes_of(db, user_id, faction_id)
    }:
        raise _error(
            status.HTTP_400_BAD_REQUEST,
            "The delivery address must use one of the receiver's address codes",
        )
    return address


# ---- requests ----


def _can_ask_for(user: User, place: Place) -> bool:
    if place.user_id is not None:
        return place.user_id == user.user_id
    return holds_manage_territory(user, place.faction_id)


def get_place(
    db: Session, territory_id: Optional[int], marker_id: Optional[int]
) -> Place:
    if territory_id is not None:
        return _territory(db, territory_id)
    return _project(db, marker_id)  # type: ignore[arg-type]


def create_request(
    db: Session, user: User, place: Place, message: Optional[str]
) -> AddressCodeRequest:
    if place.map_name not in CURRENT_MAPS:
        raise _error(
            status.HTTP_403_FORBIDDEN, "The maps of the archives get no address codes"
        )
    if not _can_ask_for(user, place):
        raise _error(
            status.HTTP_403_FORBIDDEN,
            "A faction's place needs manage_territory in it; a player's is theirs alone",
        )
    _check_place_free(db, place)
    request = AddressCodeRequest(requested_by_user_id=user.user_id, message=message)
    if isinstance(place, MapTerritory):
        request.territory_id = place.territory_id
    else:
        request.marker_id = place.marker_id
    db.add(request)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _error(
            status.HTTP_409_CONFLICT, "A request for this place is already pending"
        )
    return request


def get_request(db: Session, request_id: int) -> AddressCodeRequest:
    request = db.get(AddressCodeRequest, request_id)
    if not request:
        raise _error(status.HTTP_404_NOT_FOUND, "Request not found")
    return request


def check_pending(request: AddressCodeRequest) -> None:
    if request.status != JoinRequestStatus.PENDING.value:
        raise _error(
            status.HTTP_409_CONFLICT, "This request has already been dealt with"
        )


def close(
    request: AddressCodeRequest, new_status: JoinRequestStatus, by: Optional[User]
) -> None:
    request.status = new_status.value
    request.decided_at = utcnow()
    request.decided_by_user_id = by.user_id if by else None


def accept_request(
    db: Session, request: AddressCodeRequest, admin: User
) -> AddressCode:
    check_pending(request)
    place = request.place
    _check_place_free(db, place)
    entry = AddressCode(code=next_free_code(db))
    if isinstance(place, MapTerritory):
        entry.territory = place
        entry.territory_id = place.territory_id
    else:
        entry.marker = place
        entry.marker_id = place.marker_id
    _snapshot(entry)
    db.add(entry)
    _flush(db)
    request.code_id = entry.code_id
    close(request, JoinRequestStatus.ACCEPTED, admin)
    return entry


def requests_of(db: Session, user: User) -> list[AddressCodeRequest]:
    """What `user` asked, and what was asked for the places they manage."""
    return [
        r
        for r in db.query(AddressCodeRequest)
        .order_by(AddressCodeRequest.created_at.desc())
        .limit(500)
        if r.requested_by_user_id == user.user_id
        or (r.place is not None and _can_ask_for(user, r.place))
    ][:50]


def pending_requests(db: Session) -> list[AddressCodeRequest]:
    return (
        db.query(AddressCodeRequest)
        .filter(AddressCodeRequest.status == JoinRequestStatus.PENDING.value)
        .order_by(AddressCodeRequest.created_at)
        .all()
    )
