"""Global search: a few hits per kind of thing, only what the viewer may see.

Everything searched here is already readable without an account (factions,
players, stations, lines, trains, documents) except the schematics, which are
for logged-in players: they are left out for a visitor. Offers are not
searched at all (a private offer must never leak into a search box).
"""

from typing import Optional
from urllib.parse import urlencode

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import (Faction, GlobalRole, GlobalRoleName, Line, MapMarker,
                        MapTerritory, Schematic, Station, Train, User)
from ..misc import CURRENT_MAPS, MarkerKind
from ..schemas.search import SearchHit, SearchOut
from .faction import NO_FACTION_NAME

PER_GROUP = 5
MIN_LENGTH = 2


def like_pattern(text: str) -> str:
    """`%text%` where "%" and "_" typed by the user are plain characters."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# The dimension of each folder of the current map, as the map's links name it
# (frontend utils/maps.ts and utils/maplink.ts)
_DIMENSION_OF_MAP = {
    "OAOS_zoom": "overworld",
    "NAOS_zoom": "nether",
    "EAOS_zoom": "end",
}
_DIMENSION_LABELS = {"nether": "Nether", "end": "End"}
NAME_MAX = 60  # same limit as the map's links


def map_link(dimension: str, x: float, z: float, name: str) -> str:
    """The map opened on a place, with a pin named after it."""
    params: dict[str, str] = {}
    if dimension in _DIMENSION_LABELS:
        params["dim"] = dimension
    params["x"] = str(round(x))
    params["z"] = str(round(z))
    params["nom"] = " ".join(name.split())[:NAME_MAX].strip()
    return "/actual?" + urlencode(params)


def _subtitle(kind: str, dimension: str) -> str:
    where = _DIMENSION_LABELS.get(dimension)
    return f"{kind} · {where}" if where else kind


def _places(db: Session, pattern: str) -> list[SearchHit]:
    """Points of interest, then territories, of the current map."""
    hits: list[SearchHit] = []
    markers = (
        db.query(MapMarker)
        .filter(
            MapMarker.map_name.in_(CURRENT_MAPS),
            MapMarker.label.ilike(pattern, escape="\\"),
        )
        .order_by(func.lower(MapMarker.label), MapMarker.marker_id)
        .limit(PER_GROUP)
        .all()
    )
    for m in markers:
        dimension = _DIMENSION_OF_MAP.get(m.map_name, "overworld")
        link = map_link(dimension, m.x, m.z, m.label)
        kind = "Projet" if m.kind == MarkerKind.CITY.value else "Point d'intérêt"
        hits.append(
            SearchHit(
                title=m.label,
                subtitle=_subtitle(kind, dimension),
                link=link,
                map_link=link,
            )
        )
    if len(hits) >= PER_GROUP:
        return hits
    territories = (
        db.query(MapTerritory)
        .filter(
            MapTerritory.map_name.in_(CURRENT_MAPS),
            MapTerritory.name.ilike(pattern, escape="\\"),
        )
        .order_by(func.lower(MapTerritory.name), MapTerritory.territory_id)
        .limit(PER_GROUP - len(hits))
        .all()
    )
    for t in territories:
        points = [p for p in (t.points or []) if isinstance(p, (list, tuple))]
        if not points:
            continue
        # The middle of its corners: enough to bring it on screen
        x = sum(p[0] for p in points) / len(points)
        z = sum(p[1] for p in points) / len(points)
        dimension = _DIMENSION_OF_MAP.get(t.map_name, "overworld")
        link = map_link(dimension, x, z, t.name)
        hits.append(
            SearchHit(
                title=t.name,
                subtitle=_subtitle("Territoire", dimension),
                link=link,
                map_link=link,
            )
        )
    return hits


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
            map_link=map_link(s.dimension, s.x, s.z, s.name),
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
        places=_places(db, pattern),
    )
