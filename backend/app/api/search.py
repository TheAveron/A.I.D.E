"""Global search box: GET /search?q=

Open to visitors like the pages it points to, but only with what a visitor may
already read (schematics need an account, offers are never searched).
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.security import get_optional_user
from ..crud import search as crud
from ..crud.documents import normalize
from ..database import Faction, User, get_db
from ..schemas.search import SearchHit, SearchOut
from . import documentation as docs

router = APIRouter(prefix="/search", tags=["Search"])


def _wanted(text: str) -> str:
    return normalize(text, remove_numbers=False, join_with=" ")


def _document_hits(db: Session, text: str) -> list[SearchHit]:
    """Documents whose file name or title holds the words (accents, case and
    punctuation ignored): the server's own pages, then the factions'."""
    wanted = _wanted(text)
    if not wanted:
        return []

    def matches(doc_name: str, title: str) -> bool:
        return wanted in _wanted(doc_name) or wanted in _wanted(title)

    hits: list[SearchHit] = []
    pages = docs.DOCS_DIR / docs.CURRENT_DOCS_FOLDER
    if pages.is_dir():
        for path in sorted(pages.glob("*.md")):
            title = docs._title_of(path)
            if path.is_file() and matches(path.stem, title):
                hits.append(
                    SearchHit(
                        title=title,
                        subtitle="Documentation",
                        link=f"/documentation/{docs.CURRENT_DOCS_FOLDER}/{path.stem}",
                    )
                )
    factions = (
        db.query(Faction)
        .filter(Faction.is_approved.is_(True), Faction.deleted_at.is_(None))
        .order_by(Faction.faction_id)
        .all()
    )
    for faction in factions:
        for doc in docs._summaries(faction.name):
            if matches(doc.doc_name, doc.title):
                hits.append(
                    SearchHit(
                        title=doc.title,
                        subtitle=faction.name,
                        link=f"/faction/{faction.faction_id}/documents/{doc.doc_name}",
                    )
                )
        if len(hits) >= crud.PER_GROUP:
            break
    return hits[: crud.PER_GROUP]


@router.get("", response_model=SearchOut)
def search(
    q: str = Query("", max_length=50),
    db: Session = Depends(get_db),
    viewer: Optional[User] = Depends(get_optional_user),
):
    """Up to 5 hits per group. A query under 2 characters finds nothing."""
    text = q.strip()
    if len(text) < crud.MIN_LENGTH:
        return SearchOut(
            query=text,
            factions=[],
            players=[],
            stations=[],
            lines=[],
            trains=[],
            schematics=[],
            documents=[],
        )
    out = crud.search(db, text, viewer)
    out.documents = _document_hits(db, text)
    return out
