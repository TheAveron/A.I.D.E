"""The history of the faction documents.

The markdown file stays the current text of a document; every title and body
it had is kept here. Nothing in this module commits: a version belongs to the
transaction of the save that made it.
"""

import difflib
from enum import Enum
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import FactionDocument, FactionDocumentVersion, User
from ..database.clock import utcnow


class DocumentAction(str, Enum):
    CREATED = "created"
    EDITED = "edited"
    RESTORED = "restored"
    # Text found in the file without a matching version: written before the
    # history existed, or changed outside the site
    IMPORTED = "imported"


def file_text(title: str, content: str) -> str:
    """What the markdown file holds for this title and body."""
    return f"# {title}\n\n{content}"


def live_document(
    db: Session, faction_id: int, doc_name: str, lock: bool = False
) -> Optional[FactionDocument]:
    """The document of the faction currently named so (not deleted)."""
    query = db.query(FactionDocument).filter(
        FactionDocument.faction_id == faction_id,
        FactionDocument.doc_name == doc_name,
        FactionDocument.deleted_at.is_(None),
    )
    if lock:
        query = query.with_for_update()
    return query.order_by(FactionDocument.document_id.desc()).first()


def latest_version(
    db: Session, document: FactionDocument
) -> Optional[FactionDocumentVersion]:
    return (
        db.query(FactionDocumentVersion)
        .filter(FactionDocumentVersion.document_id == document.document_id)
        .order_by(FactionDocumentVersion.number.desc())
        .first()
    )


def add_version(
    db: Session,
    document: FactionDocument,
    action: DocumentAction,
    title: str,
    content: str,
    author: Optional[User] = None,
    restored_from: Optional[int] = None,
) -> Optional[FactionDocumentVersion]:
    """Add a version. A save or an import that changes nothing adds none
    (None); a restore always leaves its trace."""
    last = latest_version(db, document)
    if (
        action in (DocumentAction.EDITED, DocumentAction.IMPORTED)
        and last is not None
        and (last.title, last.content) == (title, content)
    ):
        return None
    number = (
        db.query(func.max(FactionDocumentVersion.number))
        .filter(FactionDocumentVersion.document_id == document.document_id)
        .scalar()
        or 0
    ) + 1
    version = FactionDocumentVersion(
        document_id=document.document_id,
        number=number,
        action=action.value,
        restored_from=restored_from,
        title=title[:200],
        content=content,
        author_user_id=author.user_id if author else None,
        author_name=author.username[:50] if author else None,
    )
    db.add(version)
    db.flush()
    return version


def track(
    db: Session, faction_id: int, doc_name: str, title: str, content: str
) -> FactionDocument:
    """The document named so, with its file's current text as last version.

    A document written before the history existed gets its row here, and a
    file changed outside the site gets an "imported" version: the history
    then always ends with what the file holds.
    """
    document = live_document(db, faction_id, doc_name, lock=True)
    if document is None:
        document = FactionDocument(
            faction_id=faction_id, doc_name=doc_name, title=title[:200]
        )
        db.add(document)
        db.flush()
    add_version(db, document, DocumentAction.IMPORTED, title, content)
    return document


def forget_live(db: Session, faction_id: int, doc_name: str) -> None:
    """A document whose file is gone without going through the site: mark
    it deleted, so that a new document can take its name."""
    document = live_document(db, faction_id, doc_name, lock=True)
    if document is not None:
        document.deleted_at = utcnow()


def mark_deleted(db: Session, document: FactionDocument, actor: User) -> None:
    document.deleted_at = utcnow()
    document.deleted_by_name = actor.username[:50]


def list_versions(db: Session, document: FactionDocument) -> list:
    """The versions of a document, newest first."""
    return (
        db.query(FactionDocumentVersion)
        .filter(FactionDocumentVersion.document_id == document.document_id)
        .order_by(FactionDocumentVersion.number.desc())
        .all()
    )


def get_version(
    db: Session, document: FactionDocument, number: int
) -> Optional[FactionDocumentVersion]:
    return (
        db.query(FactionDocumentVersion)
        .filter(
            FactionDocumentVersion.document_id == document.document_id,
            FactionDocumentVersion.number == number,
        )
        .first()
    )


def list_deleted(db: Session, faction_id: int) -> list[FactionDocument]:
    """The faction's deleted documents, last deleted first."""
    return (
        db.query(FactionDocument)
        .filter(
            FactionDocument.faction_id == faction_id,
            FactionDocument.deleted_at.is_not(None),
        )
        .order_by(FactionDocument.deleted_at.desc(), FactionDocument.document_id)
        .all()
    )


def get_deleted(
    db: Session, faction_id: int, document_id: int
) -> Optional[FactionDocument]:
    return (
        db.query(FactionDocument)
        .filter(
            FactionDocument.document_id == document_id,
            FactionDocument.faction_id == faction_id,
            FactionDocument.deleted_at.is_not(None),
        )
        .with_for_update()
        .first()
    )


def diff_lines(old: str, new: str) -> list[tuple[str, str]]:
    """Line by line differences, as ("equal" | "delete" | "insert", line)."""
    a, b = old.splitlines(), new.splitlines()
    lines: list[tuple[str, str]] = []
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            lines.extend(("equal", line) for line in a[i1:i2])
            continue
        lines.extend(("delete", line) for line in a[i1:i2])
        lines.extend(("insert", line) for line in b[j1:j2])
    return lines
