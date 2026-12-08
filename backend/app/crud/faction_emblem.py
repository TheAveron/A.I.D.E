"""Faction emblems: an image a faction's leadership sends.

Never trusted: the type comes from the first bytes (PNG, JPEG or WebP only,
so no SVG and its scripts), whatever name or Content-Type the browser gave.
The image is kept in the database (small, one per faction) and served with
the type found here, never with the sender's.
"""

import secrets
from typing import Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from ..database import Faction, FactionEmblem

MAX_EMBLEM_BYTES = 512 * 1024
_CHUNK = 64 * 1024

# (magic bytes test, media type)
_IMAGE_TYPES = (
    (lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"), "image/png"),
    (lambda b: b.startswith(b"\xff\xd8\xff"), "image/jpeg"),
    (lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP", "image/webp"),
)


async def read_emblem(upload: UploadFile) -> tuple[bytes, str]:
    """(bytes, media type) of an uploaded emblem, or 400/413."""
    chunks, total = [], 0
    while True:
        chunk = await upload.read(_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_EMBLEM_BYTES:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                f"The emblem is limited to {MAX_EMBLEM_BYTES // 1024} KB",
            )
        chunks.append(chunk)
    data = b"".join(chunks)
    for test, media_type in _IMAGE_TYPES:
        if test(data[:16]):
            return data, media_type
    raise HTTPException(
        status.HTTP_400_BAD_REQUEST, "The emblem must be a PNG, JPEG or WebP image"
    )


def get_emblem(db: Session, faction_id: int) -> Optional[FactionEmblem]:
    return db.get(FactionEmblem, faction_id)


def set_emblem(
    db: Session, faction: Faction, image: Optional[tuple[bytes, str]]
) -> Faction:
    """Replace (or, with None, remove) the emblem; commits."""
    emblem = get_emblem(db, faction.faction_id)
    if image is None:
        if emblem is not None:
            db.delete(emblem)
        faction.emblem_token = None
    else:
        data, media_type = image
        if emblem is None:
            emblem = FactionEmblem(faction_id=faction.faction_id)
            db.add(emblem)
        emblem.data = data
        emblem.media_type = media_type
        faction.emblem_token = secrets.token_hex(8)
    db.commit()
    db.refresh(faction)
    return faction
