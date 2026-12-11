"""Ghosts: people of the Discord server who changed the site from Discord
(a schematic published in the forum) before they had an account.

See app.database.models.discord_ghost: a ghost is made only by an action
that has an effect on the site, keeps a Discord id and a name, and goes
away when its owner links Discord to an account or when nothing of it is
left.
"""

from typing import Optional

from sqlalchemy import exists, or_
from sqlalchemy.orm import Session

from ..database import (DiscordAccount, DiscordGhost, Schematic,
                        SchematicVersion, User)
from ..database.clock import utcnow

NAME_MAX = 100


def find(db: Session, discord_id: str) -> Optional[DiscordGhost]:
    return db.query(DiscordGhost).filter(DiscordGhost.discord_id == discord_id).first()


def linked_user(db: Session, discord_id: str) -> Optional[User]:
    """The site account linked to this Discord account, if any."""
    link = (
        db.query(DiscordAccount).filter(DiscordAccount.discord_id == discord_id).first()
    )
    return db.get(User, link.user_id) if link else None


def touch(db: Session, discord_id: str, username: str) -> DiscordGhost:
    """The ghost of `discord_id`, made now if needed, with the name Discord
    gives today. Call it only for an action that changes the site."""
    name = (username or "").strip()[:NAME_MAX] or "?"
    ghost = find(db, discord_id)
    if ghost is None:
        ghost = DiscordGhost(discord_id=discord_id, discord_username=name)
        db.add(ghost)
    else:
        ghost.discord_username = name
    ghost.last_action_at = utcnow()
    db.flush()
    return ghost


def adopt(db: Session, user: User, discord_id: str) -> int:
    """`user` now owns this Discord account (linked or signed up with it,
    proven by Discord): what its ghost published becomes theirs, and the
    ghost goes. Returns how many schematics changed hands. The caller
    commits."""
    ghost = find(db, discord_id)
    if ghost is None:
        return 0
    moved = (
        db.query(Schematic)
        .filter(Schematic.author_ghost_id == ghost.ghost_id)
        .update(
            {Schematic.author_user_id: user.user_id, Schematic.author_ghost_id: None},
            synchronize_session=False,
        )
    )
    db.query(SchematicVersion).filter(
        SchematicVersion.uploaded_by_ghost_id == ghost.ghost_id
    ).update(
        {
            SchematicVersion.uploaded_by_user_id: user.user_id,
            SchematicVersion.uploaded_by_ghost_id: None,
        },
        synchronize_session=False,
    )
    db.delete(ghost)
    db.flush()
    db.expire_all()
    return moved


def purge_unused(db: Session) -> int:
    """Delete the ghosts nothing on the site refers to any more (their
    schematics were deleted). The caller commits."""
    used = or_(
        exists().where(Schematic.author_ghost_id == DiscordGhost.ghost_id),
        exists().where(SchematicVersion.uploaded_by_ghost_id == DiscordGhost.ghost_id),
    )
    return db.query(DiscordGhost).filter(~used).delete(synchronize_session=False)
