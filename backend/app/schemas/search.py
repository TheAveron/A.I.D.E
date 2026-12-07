from typing import Optional

from pydantic import BaseModel


class SearchHit(BaseModel):
    title: str
    subtitle: Optional[str] = None
    # Where it is in the app, e.g. "/station/3"
    link: str


class SearchOut(BaseModel):
    query: str
    factions: list[SearchHit]
    players: list[SearchHit]
    stations: list[SearchHit]
    lines: list[SearchHit]
    trains: list[SearchHit]
    schematics: list[SearchHit]
    documents: list[SearchHit]
