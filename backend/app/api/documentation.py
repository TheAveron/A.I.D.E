import logging
import os
import re
from pathlib import Path
from typing import Callable, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..crud import faction as faction_crud
from ..crud import faction_document as doc_crud
from ..crud import faction_event, normalize
from ..crud.faction_document import DocumentAction, file_text
from ..crud.faction_event import FactionEventKind
from ..database import FactionDocument, User, get_db
from ..misc import FactionPermission, check_faction_permission
from ..schemas.base import UTCDatetime

# Anchored on this file rather than on the current working directory, so the
# documents are found wherever the server is started from.
DOCS_DIR = Path(__file__).resolve().parent.parent.parent / "documents"

# Folder names taken from the URL (server, faction): letters, digits, "_" and
# "-" only - in particular no "..", which would climb out of DOCS_DIR.
_SAFE_FOLDER = re.compile(r"^[\w-]+$")

# Limits on what a faction member may write: a document is a file on the
# server's disk, so its size and the length of its file name are bounded.
MAX_TITLE_LENGTH = 200
MAX_CONTENT_LENGTH = 100_000
MAX_FILENAME_BYTES = 200  # most file systems refuse names over 255 bytes
MAX_DOCUMENTS_PER_FACTION = 200

# Two kinds of documents, kept apart:
# - the archives: the rules of former servers, frozen. They are only read, and
#   only from the folders listed here;
# - the current server, Age of Steam, in one folder: its own pages
#   (AgeOfSteam/*.md) and the documents its factions write
#   (AgeOfSteam/factions/<faction>/*.md). The file is the current text of a
#   faction document; its former versions are kept in the database
#   (crud/faction_document.py).
ARCHIVED_SERVERS = frozenset({"CubeCrusaders"})
CURRENT_DOCS_FOLDER = "AgeOfSteam"
FACTION_DOCS = (CURRENT_DOCS_FOLDER, "factions")
# Where faction documents were kept before (moved by migrate_legacy_folders)
LEGACY_FACTION_DOCS = "AOS"


def migrate_legacy_folders() -> list[str]:
    """Move the faction documents of the former layouts into
    AgeOfSteam/factions/, once (called at startup). Returns what was moved.

    - documents/AOS/<faction>/ (and AOS/_archive/) -> AgeOfSteam/factions/;
    - empty folders left directly in AgeOfSteam/ by an even older layout
      (AgeOfSteam/<faction>/) are removed, non-empty ones are kept and logged.
    Nothing is overwritten: a folder already at the target stays where it is.
    """
    moved: list[str] = []
    docs = DOCS_DIR.resolve()
    target_root = _faction_root()
    legacy = docs / LEGACY_FACTION_DOCS
    if legacy.is_dir():
        target_root.mkdir(parents=True, exist_ok=True)
        for source in sorted(legacy.iterdir()):
            target = target_root / source.name
            if target.exists():
                logger.warning("Documents not moved, %s already exists", target)
                continue
            source.rename(target)
            moved.append(f"{LEGACY_FACTION_DOCS}/{source.name}")
        try:
            legacy.rmdir()  # only if it is now empty
        except OSError:
            logger.warning("%s still holds files: kept", legacy)

    current = docs / CURRENT_DOCS_FOLDER
    if current.is_dir():
        for folder in sorted(current.iterdir()):
            if not folder.is_dir() or folder == target_root:
                continue
            try:
                folder.rmdir()
                moved.append(f"{CURRENT_DOCS_FOLDER}/{folder.name} (empty, removed)")
            except OSError:
                logger.warning("Old documents folder %s is not empty: kept", folder)
    for entry in moved:
        logger.info("Documents layout: %s", entry)
    return moved


def _faction_root() -> Path:
    """The folder holding one folder per faction (read at call time: the
    tests point DOCS_DIR elsewhere)."""
    return DOCS_DIR.resolve().joinpath(*FACTION_DOCS)


logger = logging.getLogger("aide")

router = APIRouter(prefix="/documents", tags=["Documentation"])


class DocBase(BaseModel):
    title: str
    content: str


class DocSummary(BaseModel):
    """A faction document in a listing: its name in the URLs, and its title."""

    doc_name: str
    title: str


class DocCreate(DocBase):
    """Body of POST /documents/create (the responses use plain DocBase)."""

    title: str = Field(..., max_length=MAX_TITLE_LENGTH)
    content: str = Field(..., max_length=MAX_CONTENT_LENGTH)


def move_faction_folder(old_name: str, new_name: str) -> bool:
    """Move a faction's documents folder after the faction was renamed.

    The folder is named after `normalize(name)`, so a rename that changes it
    would otherwise leave the documents behind. Returns whether a folder was
    moved; raises 409 when the new name's folder is already taken (documents
    of a deleted faction, say) rather than mixing the two.
    """
    old_folder, new_folder = normalize(old_name), normalize(new_name)
    if old_folder == new_folder:
        return False

    root = _faction_root()
    source = root / old_folder
    target = root / new_folder
    if (
        not old_folder
        or not new_folder
        or not _SAFE_FOLDER.fullmatch(old_folder)
        or not _SAFE_FOLDER.fullmatch(new_folder)
        or not source.is_dir()
    ):
        return False
    if target.exists():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A documents folder already exists for this name",
        )
    try:
        source.rename(target)
    except OSError:
        logger.exception("Could not move documents %s -> %s", source, target)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not move the faction's documents",
        )
    return True


def archive_faction_folder(name: str, faction_id: int) -> tuple[Path, Path] | None:
    """Move a deleted faction's documents out of the way, keeping them.

    They go to AgeOfSteam/factions/_archive/<folder>-<faction id>. Returns (source, target) so
    that the caller can move them back if the deletion fails, or None when
    the faction had no documents.
    """
    folder = normalize(name)
    root = _faction_root()
    source = root / folder
    if not folder or not _SAFE_FOLDER.fullmatch(folder) or not source.is_dir():
        return None
    target = root / "_archive" / f"{folder}-{faction_id}"
    if target.exists():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An archive of this faction's documents already exists",
        )
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
    except OSError:
        logger.exception("Could not archive documents %s -> %s", source, target)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not archive the faction's documents",
        )
    return source, target


def _document_path(*folders: str, doc_name: str) -> Path:
    """Path of a markdown document under DOCS_DIR, or 404.

    `doc_name` is normalized like everywhere else; folder names must be plain
    names, and the resolved path must stay inside DOCS_DIR.
    """
    not_found = HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
    )
    if not all(_SAFE_FOLDER.fullmatch(folder) for folder in folders):
        raise not_found

    name = normalize(doc_name)
    if not name:
        raise not_found

    path = DOCS_DIR.joinpath(*folders, f"{name}.md").resolve()
    if not path.is_relative_to(DOCS_DIR.resolve()):
        raise not_found
    return path


@router.post(
    "/create",
    response_model=DocBase,
    status_code=status.HTTP_201_CREATED,
)
def create_document(
    doc_info: DocCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_faction_permission(
        current_user,
        FactionPermission.MANAGE_DOCS,
        target_faction_id=current_user.faction_id,
    )

    if not normalize(doc_info.title):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The title must contain at least one letter",
        )

    doc_name = normalize(doc_info.title)
    if len(doc_name.encode("utf-8")) > MAX_FILENAME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The title is too long",
        )

    faction_name = normalize(current_user.faction.name)
    if not faction_name or len(faction_name.encode("utf-8")) > MAX_FILENAME_BYTES:
        # An empty name would put the document in the server folder itself.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This faction's name can't be used as a folder name",
        )

    file_path = DOCS_DIR.joinpath(*FACTION_DOCS, faction_name, f"{doc_name}.md")

    if file_path.parent.is_dir():
        existing = sum(1 for _ in file_path.parent.glob("*.md"))
        if existing >= MAX_DOCUMENTS_PER_FACTION:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"A faction can have at most {MAX_DOCUMENTS_PER_FACTION} documents",
            )

    faction_id = current_user.faction_id
    # A row left by a file removed outside the site must not take the name
    doc_crud.forget_live(db, faction_id, doc_name)
    document = FactionDocument(
        faction_id=faction_id, doc_name=doc_name, title=doc_info.title
    )
    db.add(document)
    db.flush()
    doc_crud.add_version(
        db,
        document,
        DocumentAction.CREATED,
        doc_info.title,
        doc_info.content,
        author=current_user,
    )
    faction_event.record(
        db,
        faction_id,
        FactionEventKind.DOCUMENT_CREATED,
        actor=current_user,
        target_name=doc_info.title,
    )

    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        # Mode "x" creates the file or fails: the check and the write are one
        # atomic step, so two requests can't both think they created it.
        with file_path.open("x", encoding="utf-8") as f:
            f.write(file_text(doc_info.title, doc_info.content))
    except FileExistsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A document with this title already exists",
        )
    except OSError:
        db.rollback()
        # The OS message contains server paths: log it, don't send it.
        logger.exception("Could not save document %s", file_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the document",
        )

    _commit_or_undo(db, file_path.unlink)
    return doc_info


def _commit_or_undo(db: Session, undo: Callable[[], object]) -> None:
    """Commit what goes with a file change, or put the file back as it was:
    the history must not miss a change, nor hold one that didn't happen."""
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Could not save the document history")
        try:
            undo()
        except OSError:
            logger.exception("Could not undo a document change")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the document",
        )


def _replace_file(path: Path, target: Path, text: str) -> None:
    """Write `text` at `target`, `path` being the document's current file
    (removed when the two differ: a new title renames the file)."""
    # Both come from normalized names, but check again where the file is
    # written: nothing outside DOCS_DIR, whatever the name holds.
    root = os.path.realpath(DOCS_DIR)
    real_target = os.path.realpath(target)
    if not real_target.startswith(root + os.sep):
        raise OSError("Document path outside the documents folder")
    target = Path(real_target)
    if target == path.resolve():
        # Replace atomically: a crash must not leave half a document.
        tmp = path.with_name(f".{path.name}.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    else:
        with target.open("x", encoding="utf-8") as f:
            f.write(text)
        path.unlink()


def _title_of(path: Path) -> str:
    """Title of a document: its first "# " heading, else its file name."""
    try:
        with path.open(encoding="utf-8") as f:
            first_line = f.readline().strip()
    except (OSError, UnicodeDecodeError):
        first_line = ""
    if first_line.startswith("# ") and first_line[2:].strip():
        return first_line[2:].strip()
    return path.stem


class FactionDocs(BaseModel):
    """A faction and the documents it has written."""

    faction_id: int
    faction_name: str
    documents: list[DocSummary]


@router.get("/factions", response_model=list[FactionDocs])
def list_all_faction_documents(db: Session = Depends(get_db)):
    """Every faction that has written documents, with them (public, like
    reading them): the documentation page of the current server lists them."""
    listing = []
    for faction in faction_crud.list_factions(db, limit=1000):
        documents = _summaries(faction.name)
        if documents:
            listing.append(
                FactionDocs(
                    faction_id=faction.faction_id,
                    faction_name=faction.name,
                    documents=documents,
                )
            )
    return sorted(listing, key=lambda f: f.faction_name.lower())


@router.get(
    "/faction/{faction_id}",
    response_model=list[DocSummary],
    status_code=status.HTTP_200_OK,
)
def list_faction_documents(faction_id: int, db: Session = Depends(get_db)):
    """The documents a faction has written, by file name."""
    faction = faction_crud.get_faction(db, faction_id)
    if not faction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Faction not found"
        )
    return _summaries(faction.name)


def _summaries(faction_name: str) -> list[DocSummary]:
    """The documents in the folder of the faction named so (sorted)."""
    folder = normalize(faction_name)
    if not folder or not _SAFE_FOLDER.fullmatch(folder):
        return []
    directory = DOCS_DIR.joinpath(*FACTION_DOCS, folder).resolve()
    if not directory.is_relative_to(DOCS_DIR.resolve()) or not directory.is_dir():
        return []

    files = sorted(directory.glob("*.md"))[:MAX_DOCUMENTS_PER_FACTION]
    return [
        DocSummary(
            doc_name=path.stem,
            title=_title_of(path),
        )
        for path in files
        if path.is_file()
    ]


def _faction_folder(db: Session, faction_id: int) -> Path:
    """The folder of a faction's documents, or 404 for an unknown faction."""
    faction = faction_crud.get_faction(db, faction_id)
    if not faction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Faction not found"
        )
    folder = normalize(faction.name)
    if not folder or not _SAFE_FOLDER.fullmatch(folder):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    return _faction_root() / folder


def _split_title(text: str, fallback: str) -> tuple[str, str]:
    """A stored document as (title, body): the "# " first line is the title."""
    first, _, rest = text.partition("\n")
    if first.startswith("# ") and first[2:].strip():
        return first[2:].strip(), rest.lstrip("\n")
    return fallback, text


@router.get(
    "/faction/{faction_id}/{doc_name}",
    response_model=DocBase,
    status_code=status.HTTP_200_OK,
)
def get_faction_document_for_edit(
    faction_id: int, doc_name: str, db: Session = Depends(get_db)
):
    """A faction document split into its title and body (for an editor)."""
    folder = _faction_folder(db, faction_id)
    path = _document_path(*FACTION_DOCS, folder.name, doc_name=doc_name)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        logger.exception("Could not read document %s", path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not read the document",
        )
    title, body = _split_title(text, path.stem)
    return DocBase(title=title, content=body)


@router.put(
    "/faction/{faction_id}/{doc_name}",
    response_model=DocBase,
    status_code=status.HTTP_200_OK,
)
def update_document(
    faction_id: int,
    doc_name: str,
    doc_info: DocCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Rewrite a document of one's faction; a new title renames its file."""
    check_faction_permission(
        current_user, FactionPermission.MANAGE_DOCS, target_faction_id=faction_id
    )
    folder = _faction_folder(db, faction_id)
    path = _document_path(*FACTION_DOCS, folder.name, doc_name=doc_name)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )

    _rewrite(
        db,
        current_user,
        faction_id,
        path,
        doc_info.title,
        doc_info.content,
        DocumentAction.EDITED,
        FactionEventKind.DOCUMENT_UPDATED,
    )
    return doc_info


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        logger.exception("Could not read document %s", path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not read the document",
        )


def _tracked(db: Session, faction_id: int, path: Path) -> tuple[FactionDocument, str]:
    """The history row of an existing document file, and the file's text
    (recorded as a version first if the history doesn't have it yet)."""
    text = _read_text(path)
    title, body = _split_title(text, path.stem)
    return doc_crud.track(db, faction_id, path.stem, title, body), text


def _rewrite(
    db: Session,
    user: User,
    faction_id: int,
    path: Path,
    title: str,
    content: str,
    action: DocumentAction,
    event: FactionEventKind,
    restored_from: Optional[int] = None,
) -> None:
    """Give an existing document a new title and body, with its version."""
    new_name = normalize(title)
    if not new_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The title must contain at least one letter",
        )
    if len(new_name.encode("utf-8")) > MAX_FILENAME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="The title is too long"
        )

    document, old_text = _tracked(db, faction_id, path)
    target = path.with_name(f"{new_name}.md")
    if target != path:
        doc_crud.forget_live(db, faction_id, new_name)
    doc_crud.add_version(
        db, document, action, title, content, author=user, restored_from=restored_from
    )
    document.doc_name = new_name
    document.title = title[:200]
    faction_event.record(
        db,
        faction_id,
        event,
        actor=user,
        target_name=title,
        # the version brought back
        detail=str(restored_from) if restored_from else None,
    )

    try:
        _replace_file(path, target, file_text(title, content))
    except FileExistsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A document with this title already exists",
        )
    except OSError:
        db.rollback()
        logger.exception("Could not save document %s", path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the document",
        )
    _commit_or_undo(db, lambda: _replace_file(target, path, old_text))


@router.delete(
    "/faction/{faction_id}/{doc_name}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_document(
    faction_id: int,
    doc_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a document of one's faction."""
    check_faction_permission(
        current_user, FactionPermission.MANAGE_DOCS, target_faction_id=faction_id
    )
    folder = _faction_folder(db, faction_id)
    path = _document_path(*FACTION_DOCS, folder.name, doc_name=doc_name)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    # Recorded first: a document deleted is kept in its history
    document, text = _tracked(db, faction_id, path)
    doc_crud.mark_deleted(db, document, current_user)
    faction_event.record(
        db,
        faction_id,
        FactionEventKind.DOCUMENT_DELETED,
        actor=current_user,
        target_name=document.title,
    )
    try:
        path.unlink()
    except FileNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    except OSError:
        db.rollback()
        logger.exception("Could not delete document %s", path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete the document",
        )
    _commit_or_undo(db, lambda: path.write_text(text, encoding="utf-8"))
    return None


# --- History -----------------------------------------------------------------


class VersionSummary(BaseModel):
    number: int
    action: str
    restored_from: Optional[int]
    title: str
    author_name: Optional[str]
    created_at: UTCDatetime


class VersionOut(VersionSummary):
    content: str


class DiffLine(BaseModel):
    op: Literal["equal", "delete", "insert"]
    text: str


class VersionDiff(BaseModel):
    """What changed from version `against` (None: nothing before) to `number`."""

    number: int
    against: Optional[int]
    lines: list[DiffLine]


class DeletedDocument(BaseModel):
    document_id: int
    doc_name: str
    title: str
    deleted_at: Optional[UTCDatetime]
    deleted_by_name: Optional[str]


class DocumentHistory(BaseModel):
    doc_name: str
    title: str
    versions: list[VersionSummary]


def _check_member(user: User, faction_id: int) -> None:
    """The history is the faction's own: a version taken off the public
    document on purpose must not stay readable by everybody."""
    if user.faction_id != faction_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the faction's members can read its document history",
        )


def _history_of(
    db: Session, faction_id: int, doc_name: str, user: User
) -> tuple[FactionDocument, Path]:
    """The history row and file of a faction's current document, for one
    of its members (an untracked document gets its first version here)."""
    _check_member(user, faction_id)
    folder = _faction_folder(db, faction_id)
    path = _document_path(*FACTION_DOCS, folder.name, doc_name=doc_name)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    document, _ = _tracked(db, faction_id, path)
    return document, path


def _version_of(db: Session, document: FactionDocument, number: int):
    version = doc_crud.get_version(db, document, number)
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Version not found"
        )
    return version


@router.get("/faction/{faction_id}/{doc_name}/versions", response_model=DocumentHistory)
def list_document_versions(
    faction_id: int,
    doc_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The versions of a faction document, newest first (members only)."""
    document, _ = _history_of(db, faction_id, doc_name, current_user)
    versions = doc_crud.list_versions(db, document)
    db.commit()  # keeps the first version of a document seen for the first time
    return DocumentHistory(
        doc_name=document.doc_name,
        title=document.title,
        versions=[
            VersionSummary.model_validate(v, from_attributes=True) for v in versions
        ],
    )


@router.get(
    "/faction/{faction_id}/{doc_name}/versions/{number}", response_model=VersionOut
)
def get_document_version(
    faction_id: int,
    doc_name: str,
    number: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """One version of a faction document, with its body (members only)."""
    document, _ = _history_of(db, faction_id, doc_name, current_user)
    version = _version_of(db, document, number)
    out = VersionOut.model_validate(version, from_attributes=True)
    db.commit()
    return out


@router.get(
    "/faction/{faction_id}/{doc_name}/versions/{number}/diff",
    response_model=VersionDiff,
)
def diff_document_version(
    faction_id: int,
    doc_name: str,
    number: int,
    against: Optional[int] = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """What a version changed, line by line, from the one before it (or
    from version `against`). Members only."""
    document, _ = _history_of(db, faction_id, doc_name, current_user)
    version = _version_of(db, document, number)
    if against is None and number > 1:
        against = number - 1
    old = _version_of(db, document, against) if against else None
    lines = doc_crud.diff_lines(
        file_text(old.title, old.content) if old else "",
        file_text(version.title, version.content),
    )
    db.commit()
    return VersionDiff(
        number=number,
        against=against,
        lines=[DiffLine(op=op, text=text) for op, text in lines],
    )


@router.post(
    "/faction/{faction_id}/{doc_name}/versions/{number}/restore",
    response_model=DocSummary,
)
def restore_document_version(
    faction_id: int,
    doc_name: str,
    number: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Make a former version the current text again. Nothing is lost: the
    restore is a new version, after the one it replaces."""
    check_faction_permission(
        current_user, FactionPermission.MANAGE_DOCS, target_faction_id=faction_id
    )
    document, path = _history_of(db, faction_id, doc_name, current_user)
    version = _version_of(db, document, number)
    last = doc_crud.latest_version(db, document)
    if last and (last.title, last.content) == (version.title, version.content):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This version is already the current text",
        )
    title, content = version.title, version.content
    _rewrite(
        db,
        current_user,
        faction_id,
        path,
        title,
        content,
        DocumentAction.RESTORED,
        FactionEventKind.DOCUMENT_RESTORED,
        restored_from=number,
    )
    return DocSummary(doc_name=normalize(title), title=title)


@router.get("/deleted/faction/{faction_id}", response_model=list[DeletedDocument])
def list_deleted_documents(
    faction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The faction's deleted documents, last deleted first (members only)."""
    _check_member(current_user, faction_id)
    return doc_crud.list_deleted(db, faction_id)


@router.post(
    "/deleted/faction/{faction_id}/{document_id}/restore",
    response_model=DocSummary,
)
def restore_deleted_document(
    faction_id: int,
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Bring back a deleted document, as its last version."""
    check_faction_permission(
        current_user, FactionPermission.MANAGE_DOCS, target_faction_id=faction_id
    )
    folder = _faction_folder(db, faction_id)
    document = doc_crud.get_deleted(db, faction_id, document_id)
    last = doc_crud.latest_version(db, document) if document else None
    if document is None or last is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    path = _document_path(*FACTION_DOCS, folder.name, doc_name=document.doc_name)
    if path.exists() or doc_crud.live_document(db, faction_id, document.doc_name):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A document with this title already exists",
        )
    if path.parent.is_dir():
        if sum(1 for _ in path.parent.glob("*.md")) >= MAX_DOCUMENTS_PER_FACTION:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"A faction can have at most {MAX_DOCUMENTS_PER_FACTION} documents",
            )

    document.deleted_at = None
    document.deleted_by_name = None
    doc_crud.add_version(
        db,
        document,
        DocumentAction.RESTORED,
        last.title,
        last.content,
        author=current_user,
        restored_from=last.number,
    )
    faction_event.record(
        db,
        faction_id,
        FactionEventKind.DOCUMENT_RESTORED,
        actor=current_user,
        target_name=last.title,
    )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as f:
            f.write(file_text(last.title, last.content))
    except FileExistsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A document with this title already exists",
        )
    except OSError:
        db.rollback()
        logger.exception("Could not restore document %s", path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the document",
        )
    _commit_or_undo(db, path.unlink)
    return DocSummary(doc_name=document.doc_name, title=last.title)


def _read_document(path: Path) -> DocBase:
    """A whole markdown document (title included), or 404 / 500."""
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        logger.exception("Could not read document %s", path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not read the document",
        )
    return DocBase(title=path.stem, content=content)


@router.get("/aos/{doc_name}", response_model=DocBase)
def get_current_document(doc_name: str):
    """A page of the current server's documentation."""
    return _read_document(_document_path(CURRENT_DOCS_FOLDER, doc_name=doc_name))


def _archived_server(server: str) -> str:
    """The folder of a former server, or 404: nothing else is an archive."""
    if server not in ARCHIVED_SERVERS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    return server


# The archives are only read: there is, on purpose, no route writing to them.
@router.get("/archives/{server}/{doc_name}", response_model=DocBase)
def get_archived_document(server: str, doc_name: str):
    return _read_document(_document_path(_archived_server(server), doc_name=doc_name))


@router.get("/archives/{server}/{folder}/{doc_name}", response_model=DocBase)
def get_archived_document_in_folder(server: str, folder: str, doc_name: str):
    return _read_document(
        _document_path(_archived_server(server), folder, doc_name=doc_name)
    )
