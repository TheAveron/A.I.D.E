from typing import Optional

from pydantic import BaseModel


class SearchHit(BaseModel):
    title: str
    subtitle: Optional[str] = None
    # Where it is in the app, e.g. "/station/3"
    link: str
    # Where it is on the map ("/actual?x=..&z=..&nom=.."), if it has a place
    map_link: Optional[str] = None


class SearchOut(BaseModel):
    query: str
    factions: list[SearchHit]
    players: list[SearchHit]
    stations: list[SearchHit]
    lines: list[SearchHit]
    trains: list[SearchHit]
    schematics: list[SearchHit]
    documents: list[SearchHit]
    # Points of interest and territories of the current map: their link is the map
    places: list[SearchHit] = []
