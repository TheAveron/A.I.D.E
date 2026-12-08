import logging
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..crud import faction as faction_crud
from ..crud import faction_event, normalize
from ..crud.faction_event import FactionEventKind
from ..database import User, get_db
from ..misc import FactionPermission, check_faction_permission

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
#   (AgeOfSteam/factions/<faction>/*.md, not versioned).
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

    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        # Mode "x" creates the file or fails: the check and the write are one
        # atomic step, so two requests can't both think they created it.
        with file_path.open("x", encoding="utf-8") as f:
            f.write(f"# {doc_info.title}\n\n{doc_info.content}")
    except FileExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A document with this title already exists",
        )
    except OSError:
        # The OS message contains server paths: log it, don't send it.
        logger.exception("Could not save document %s", file_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the document",
        )

    _record_document_event(
        db, current_user, FactionEventKind.DOCUMENT_CREATED, doc_info.title
    )
    return doc_info


def _record_document_event(
    db: Session, actor: User, kind: FactionEventKind, title: str
) -> None:
    """Tell the faction's feed; the file is already written, so a failure
    here is logged and doesn't turn the request into an error."""
    try:
        faction_event.record(db, actor.faction_id, kind, actor=actor, target_name=title)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Could not record the document event %s", kind.value)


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

    new_name = normalize(doc_info.title)
    if not new_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The title must contain at least one letter",
        )
    if len(new_name.encode("utf-8")) > MAX_FILENAME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="The title is too long"
        )

    target = path.with_name(f"{new_name}.md")
    text = f"# {doc_info.title}\n\n{doc_info.content}"
    try:
        if target == path:
            # Replace atomically: a crash must not leave half a document.
            tmp = path.with_name(f".{path.name}.tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(path)
        else:
            with target.open("x", encoding="utf-8") as f:
                f.write(text)
            path.unlink()
    except FileExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A document with this title already exists",
        )
    except OSError:
        logger.exception("Could not save document %s", path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the document",
        )
    _record_document_event(
        db, current_user, FactionEventKind.DOCUMENT_UPDATED, doc_info.title
    )
    return doc_info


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
    title = _title_of(path) if path.is_file() else doc_name
    try:
        path.unlink()
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        )
    except OSError:
        logger.exception("Could not delete document %s", path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete the document",
        )
    _record_document_event(db, current_user, FactionEventKind.DOCUMENT_DELETED, title)
    return None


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
