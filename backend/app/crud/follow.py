"""Following a line, a station or a faction, and telling the followers.

A follower of a line, or of a station one of its stops serves, is told when
a notice (disruption, works, closure) is published on the line and when it
is closed. A follower of a faction is told of its public announcements and
of its events. Members of the faction are not counted as followers: they
already get every announcement and event of their faction.

Nothing here commits: the callers do.
"""

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import (Announcement, Faction, Follow, Line, LineNotice,
                        LineStop, ServerEvent, Station, User)
from ..database.clock import utcnow
from .notification import notify_many

# Lines, stations and factions together
MAX_PER_USER = 200

TARGETS = ("line", "station", "faction")

STATUS_LABELS = {
    "DISRUPTED": "Perturbation",
    "WORKS": "Travaux",
    "CLOSED": "Fermeture",
}


def _error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def _column(target: str):
    if target == "line":
        return Follow.line_id
    if target == "station":
        return Follow.station_id
    if target == "faction":
        return Follow.faction_id
    raise _error(status.HTTP_404_NOT_FOUND, "Unknown kind of follow")


def resolve(db: Session, target: str, key: str) -> int:
    """The id of what is followed: a line by its code, a station or a
    faction by its id."""
    if target == "line":
        line = db.query(Line).filter(Line.code == key.upper()).first()
        if line is None:
            raise _error(status.HTTP_404_NOT_FOUND, "Line not found")
        return line.line_id
    _column(target)
    if not key.isdigit():
        raise _error(status.HTTP_404_NOT_FOUND, f"{target.capitalize()} not found")
    if target == "station":
        station = db.get(Station, int(key))
        if station is None:
            raise _error(status.HTTP_404_NOT_FOUND, "Station not found")
        return station.station_id
    faction = db.get(Faction, int(key))
    if faction is None or faction.deleted_at is not None:
        raise _error(status.HTTP_404_NOT_FOUND, "Faction not found")
    return faction.faction_id


def follow(db: Session, user: User, target: str, target_id: int) -> Follow:
    """Follow (doing it twice changes nothing)."""
    column = _column(target)
    existing = (
        db.query(Follow)
        .filter(Follow.user_id == user.user_id, column == target_id)
        .first()
    )
    if existing is not None:
        return existing
    count = db.query(Follow).filter(Follow.user_id == user.user_id).count()
    if count >= MAX_PER_USER:
        raise _error(
            status.HTTP_409_CONFLICT,
            f"You can't follow more than {MAX_PER_USER} lines, stations and factions",
        )
    row = Follow(user_id=user.user_id, **{f"{target}_id": target_id})
    db.add(row)
    return row


def unfollow(db: Session, user: User, target: str, target_id: int) -> None:
    db.query(Follow).filter(
        Follow.user_id == user.user_id, _column(target) == target_id
    ).delete(synchronize_session=False)


def list_follows(db: Session, user: User) -> list[dict]:
    """What the user follows, lines then stations then factions, each by
    name. A deleted faction is left out."""
    rows = (
        db.query(Follow)
        .filter(Follow.user_id == user.user_id)
        .order_by(Follow.created_at, Follow.follow_id)
        .all()
    )
    out: dict[str, list[dict]] = {target: [] for target in TARGETS}
    for row in rows:
        if row.line_id is not None:
            line = db.get(Line, row.line_id)
            out["line"].append(
                {
                    "target": "line",
                    "key": line.code,
                    "name": f"{line.code} {line.name}" if line.name else line.code,
                    "color": line.color,
                    "link": f"/line/{line.code}",
                    "created_at": row.created_at,
                }
            )
        elif row.station_id is not None:
            station = db.get(Station, row.station_id)
            out["station"].append(
                {
                    "target": "station",
                    "key": str(station.station_id),
                    "name": station.name,
                    "color": None,
                    "link": f"/station/{station.station_id}",
                    "created_at": row.created_at,
                }
            )
        else:
            faction = db.get(Faction, row.faction_id)
            if faction is None or faction.deleted_at is not None:
                continue
            out["faction"].append(
                {
                    "target": "faction",
                    "key": str(faction.faction_id),
                    "name": faction.name,
                    "color": faction.color,
                    "link": f"/faction/{faction.faction_id}",
                    "created_at": row.created_at,
                }
            )
    return out["line"] + out["station"] + out["faction"]


def line_followers(db: Session, line: Line) -> list[int]:
    """Who follows the line, or one of the stations it stops at."""
    station_ids = [
        station_id
        for (station_id,) in db.query(LineStop.station_id).filter(
            LineStop.line_id == line.line_id
        )
    ]
    query = db.query(Follow.user_id).filter(Follow.line_id == line.line_id)
    users = [user_id for (user_id,) in query]
    if station_ids:
        users += [
            user_id
            for (user_id,) in db.query(Follow.user_id).filter(
                Follow.station_id.in_(station_ids)
            )
        ]
    return list(dict.fromkeys(users))


def faction_followers(db: Session, faction_id: int) -> list[int]:
    """Who follows the faction without being a member."""
    return [
        user_id
        for (user_id,) in db.query(Follow.user_id)
        .join(User, User.user_id == Follow.user_id)
        .filter(Follow.faction_id == faction_id)
        .filter((User.faction_id.is_(None)) | (User.faction_id != faction_id))
    ]


def _line_label(line: Line) -> str:
    return f"{line.code} {line.name}" if line.name else line.code


def notice_published(
    db: Session, line: Line, notice: LineNotice, author: Optional[User]
) -> None:
    label = STATUS_LABELS.get(notice.status, "Avis")
    if notice.starts_at > utcnow():
        label += " à venir"
    notify_many(
        db,
        _without(line_followers(db, line), author),
        "followed_line",
        f"{label} sur la ligne {_line_label(line)} : {notice.message}",
        f"/line/{line.code}",
    )


def notice_closed(
    db: Session, line: Line, notice: LineNotice, author: Optional[User]
) -> None:
    label = STATUS_LABELS.get(notice.status, "Avis")
    now = utcnow()
    others = (
        db.query(LineNotice.notice_id)
        .filter(
            LineNotice.line_id == line.line_id,
            LineNotice.notice_id != notice.notice_id,
            LineNotice.closed_at.is_(None),
            LineNotice.starts_at <= now,
            or_(LineNotice.ends_at.is_(None), LineNotice.ends_at > now),
        )
        .first()
    )
    after = "d'autres avis restent en cours" if others else "retour à la normale"
    notify_many(
        db,
        _without(line_followers(db, line), author),
        "followed_line",
        f"Ligne {_line_label(line)} : fin de l'avis « {label} », {after}",
        f"/line/{line.code}",
    )


def announcement_published(
    db: Session, faction: Faction, announcement: Announcement, author: User
) -> None:
    notify_many(
        db,
        _without(faction_followers(db, faction.faction_id), author),
        "followed_faction",
        f"Annonce de {faction.name} : {announcement.title}",
        f"/faction/{faction.faction_id}",
    )


def event_published(
    db: Session, faction: Faction, event: ServerEvent, author: User
) -> None:
    notify_many(
        db,
        _without(faction_followers(db, faction.faction_id), author),
        "followed_faction",
        f"{faction.name} organise « {event.title} »",
        f"/evenements#evenement-{event.event_id}",
    )


def _without(user_ids: list[int], author: Optional[User]) -> list[int]:
    if author is None:
        return user_ids
    return [user_id for user_id in user_ids if user_id != author.user_id]
