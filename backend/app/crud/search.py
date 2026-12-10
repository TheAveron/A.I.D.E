"""Global search: a few hits per kind of thing, only what the viewer may see.

Everything searched here is already readable without an account (factions,
players, stations, lines, trains, documents) except the schematics, which are
for logged-in players: they are left out for a visitor. Offers are not
searched at all (a private offer must never leak into a search box).
"""

from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import (Faction, GlobalRole, GlobalRoleName, Line, Schematic,
                        Station, Train, User)
from ..schemas.search import SearchHit, SearchOut
from .faction import NO_FACTION_NAME

PER_GROUP = 5
MIN_LENGTH = 2


def like_pattern(text: str) -> str:
    """`%text%` where "%" and "_" typed by the user are plain characters."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def search(db: Session, text: str, viewer: Optional[User]) -> SearchOut:
    """Every group but the documents (files: see api/search.py)."""
    pattern = like_pattern(text)

    factions_query = db.query(Faction).filter(
        Faction.is_approved.is_(True),
        Faction.deleted_at.is_(None),
        Faction.name != NO_FACTION_NAME,
    )
    factions = [
        SearchHit(title=f.name, link=f"/faction/{f.faction_id}")
        for f in factions_query.filter(Faction.name.ilike(pattern, escape="\\"))
        .order_by(func.lower(Faction.name))
        .limit(PER_GROUP)
        .all()
    ]

    # Admins run the server, they don't play it (same rule as the member count)
    admins = db.query(GlobalRole.user_id).filter(
        GlobalRole.role == GlobalRoleName.ADMIN.value
    )
    players = [
        SearchHit(title=u.username, link=f"/user/{u.user_id}")
        for u in db.query(User)
        .filter(User.user_id.not_in(admins), User.username.ilike(pattern, escape="\\"))
        .order_by(func.lower(User.username))
        .limit(PER_GROUP)
        .all()
    ]

    stations = [
        SearchHit(
            title=s.name,
            subtitle=s.dimension,
            link=f"/station/{s.station_id}",
        )
        for s in db.query(Station)
        .filter(Station.name.ilike(pattern, escape="\\"))
        .order_by(func.lower(Station.name), Station.station_id)
        .limit(PER_GROUP)
        .all()
    ]

    lines = [
        SearchHit(
            title=f"Ligne {line.code}" + (f" · {line.name}" if line.name else ""),
            link=f"/line/{line.code}",
        )
        for line in db.query(Line)
        .filter(
            or_(
                Line.code.ilike(pattern, escape="\\"),
                Line.name.ilike(pattern, escape="\\"),
            )
        )
        .order_by(Line.code)
        .limit(PER_GROUP)
        .all()
    ]

    train_pattern = pattern
    trains = [
        SearchHit(
            title=t.display_name,
            subtitle=t.owner_name,
            link=f"/train/{t.train_id}",
        )
        for t in db.query(Train)
        .join(Line, Line.line_id == Train.line_id)
        .filter(
            Train.retired_at.is_(None),
            or_(
                Train.common_name.ilike(train_pattern, escape="\\"),
                Train.legacy_id.ilike(train_pattern, escape="\\"),
                Line.code.ilike(train_pattern, escape="\\"),
            ),
        )
        .order_by(Line.code, Train.number, Train.train_id)
        .limit(PER_GROUP)
        .all()
    ]

    schematics: list[SearchHit] = []
    if viewer is not None:  # the gallery is for logged-in players
        schematics = [
            SearchHit(title=s.title, link=f"/schematique/{s.schematic_id}")
            for s in db.query(Schematic)
            .filter(
                Schematic.title.ilike(pattern, escape="\\"),
                Schematic.hidden_at.is_(None),
            )
            .order_by(Schematic.updated_at.desc(), Schematic.schematic_id.desc())
            .limit(PER_GROUP)
            .all()
        ]

    return SearchOut(
        query=text,
        factions=factions,
        players=players,
        stations=stations,
        lines=lines,
        trains=trains,
        schematics=schematics,
        documents=[],
    )
