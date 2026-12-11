"""The schematics forum of the Discord server, seen from the site: Discord is
the main place to publish, the gallery follows.

- a post with a .nbt file makes a schematic (the post's title, its first
  message as description, the forum's tags, its first image as preview);
  a post opened without one becomes a schematic when its author adds the
  file in a later message;
- a .nbt file posted by the author in their post adds a version;
- the post's title, tags or first message changed on Discord change the
  schematic (only for one published on Discord: one published on the site
  is changed on the site);
- a post deleted on Discord (moderation) hides the schematic.

The answers of the others stay on Discord: the bot sends nothing of a
message without a .nbt file, apart from a post's first message. Whoever has
no site account yet becomes a ghost (crud/discord_ghost.py), only once the
site keeps something of theirs.

The bot sends what it saw through the internal API (api/bot_internal.py);
each function takes the request's session and commits itself. What the bot
should answer on Discord comes back as French text.
"""

import logging
from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..database import (DiscordFeed, DiscordGhost, DiscordThread, Schematic,
                        SchematicVersion, User)
from ..schemas.schematic import (MAX_COMMENT_LENGTH, MAX_TAGS, clean_tag,
                                 clean_title)
from . import discord as crud_discord
from . import discord_ghost
from . import schematic as crud

logger = logging.getLogger("aide")

DESCRIPTION_MAX = 5000
UNTITLED = "Sans titre"

CREATED = "created"
VERSION = "version"
UPDATED = "updated"
HIDDEN = "hidden"
REFUSED = "refused"
IGNORED = "ignored"


@dataclass(frozen=True)
class ForumFile:
    name: str
    data: bytes


@dataclass(frozen=True)
class ForumMessage:
    """A message of a post of the schematics forum, as the bot saw it."""

    forum_id: str
    thread_id: str
    message_id: str
    # Who opened the post (None when Discord did not say)
    thread_owner_id: Optional[str]
    author_id: str
    author_name: str
    thread_title: str
    thread_tags: list[str]
    # The post's first message (the description), and this message's text
    starter_text: Optional[str]
    text: Optional[str]
    file: Optional[ForumFile] = None
    file_too_large: bool = False
    preview: Optional[ForumFile] = None


@dataclass(frozen=True)
class Outcome:
    status: str
    # What the bot answers in the post (None: nothing)
    reply: Optional[str] = None
    schematic_id: Optional[int] = None


def forum_id(db: Session) -> Optional[str]:
    """The schematics forum, when its feed is on."""
    return crud_discord.feed_channel(db, DiscordFeed.SCHEMATICS)


def schematic_of_thread(db: Session, forum: str, thread_id: str) -> Optional[Schematic]:
    row = (
        db.query(DiscordThread)
        .filter(
            DiscordThread.thread_id == thread_id,
            DiscordThread.channel_id == forum,
            DiscordThread.thread_key.like("schematic:%"),
        )
        .first()
    )
    if row is None:
        return None
    try:
        schematic_id = int(row.thread_key.split(":", 1)[1])
    except ValueError:
        return None
    return db.get(Schematic, schematic_id)


def _link(site_url: str, schematic_id: int) -> str:
    return f"{site_url}/schematique/{schematic_id}"


def _tags(names: list[str]) -> list[str]:
    """The forum's tags that make valid tags of the site, at most MAX_TAGS."""
    tags: list[str] = []
    for name in names:
        try:
            tag = clean_tag(name)
        except ValueError:
            continue
        if tag not in tags:
            tags.append(tag)
    return tags[:MAX_TAGS]


def _title(value: str) -> str:
    try:
        return clean_title(value)
    except ValueError:
        return UNTITLED


def _cut(text: Optional[str], limit: int) -> Optional[str]:
    text = (text or "").strip()
    return text[:limit] or None


def _preview(file: Optional[ForumFile]) -> Optional[tuple[bytes, str, str]]:
    """The post's image as preview, when it is one the site accepts."""
    if file is None or not file.data or len(file.data) > crud.MAX_PREVIEW_BYTES:
        return None
    try:
        ext, media_type = crud.check_image(file.data)
    except HTTPException:
        return None
    return file.data, ext, media_type


def _is_author(db: Session, schematic: Schematic, discord_id: str) -> bool:
    """Whether this Discord account is the schematic's author: their ghost,
    or the site account linked to it."""
    if schematic.author_ghost is not None:
        return schematic.author_ghost.discord_id == discord_id
    if schematic.author_user_id is None:
        return False
    user = discord_ghost.linked_user(db, discord_id)
    return user is not None and user.user_id == schematic.author_user_id


def _author(db: Session, message: ForumMessage) -> tuple[Optional[User], bool]:
    """(their linked account, or None: a ghost is needed)."""
    user = discord_ghost.linked_user(db, message.author_id)
    return user, user is None


def _ghost(db: Session, message: ForumMessage) -> DiscordGhost:
    return discord_ghost.touch(db, message.author_id, message.author_name)


def _unreadable(file: ForumFile) -> str:
    return (
        f"Le fichier « {file.name[:100]} » n'a pas pu être lu comme une structure "
        "Minecraft (.nbt) : il n'est pas repris sur le site."
    )


TOO_LARGE = (
    f"Le fichier .nbt dépasse {crud.MAX_NBT_BYTES // (1024 * 1024)} Mo : "
    "il n'est pas repris sur le site."
)


def import_message(db: Session, message: ForumMessage, site_url: str) -> Outcome:
    """What a message of the forum changes on the site."""
    forum = forum_id(db)
    if forum is None or forum != message.forum_id:
        return Outcome(IGNORED)
    schematic = schematic_of_thread(db, forum, message.thread_id)
    if schematic is not None:
        return _new_version(db, schematic, message, site_url)
    return _new_schematic(db, forum, message, site_url)


def _new_schematic(
    db: Session, forum: str, message: ForumMessage, site_url: str
) -> Outcome:
    # Only the one who opened the post turns it into a schematic
    if message.thread_owner_id and message.author_id != message.thread_owner_id:
        return Outcome(IGNORED)
    if message.file_too_large:
        return Outcome(REFUSED, TOO_LARGE)
    if message.file is None:
        return Outcome(IGNORED)
    user, needs_ghost = _author(db, message)
    try:
        crud.check_structure(message.file.name, message.file.data)
        ghost = _ghost(db, message) if needs_ghost else None
        schematic = crud.create_schematic(
            db,
            user,
            title=_title(message.thread_title),
            description=_cut(message.starter_text, DESCRIPTION_MAX),
            tags=_tags(message.thread_tags),
            data=message.file.data,
            filename=message.file.name,
            preview=_preview(message.preview),
            ghost=ghost,
            discord_post=(forum, message.thread_id, message.message_id),
        )
    except HTTPException as exc:
        db.rollback()
        logger.info("Forum post %s not imported: %s", message.thread_id, exc.detail)
        if exc.status_code == 400:
            return Outcome(REFUSED, _unreadable(message.file))
        return Outcome(REFUSED, "Le site n'a pas pu enregistrer ce schematic.")
    reply = f"Ajouté à la galerie du site : {_link(site_url, schematic.schematic_id)}"
    if needs_ghost:
        reply += (
            "\nCrée ton compte sur le site avec Discord pour le retrouver sur "
            "ton profil."
        )
    return Outcome(CREATED, reply, schematic.schematic_id)


def _new_version(
    db: Session, schematic: Schematic, message: ForumMessage, site_url: str
) -> Outcome:
    if schematic.hidden_at is not None:
        return Outcome(IGNORED)
    if message.message_id == message.thread_id:
        return Outcome(IGNORED)  # the post's first message: already imported
    if message.file is None and not message.file_too_large:
        return Outcome(IGNORED)
    already = (
        db.query(SchematicVersion.version_id)
        .filter(SchematicVersion.discord_message_id == message.message_id)
        .first()
    )
    if already:
        return Outcome(IGNORED)
    if not _is_author(db, schematic, message.author_id):
        return Outcome(
            REFUSED,
            "Seul l'auteur du schematic peut en ajouter une version : ce fichier "
            "reste sur Discord.",
        )
    if message.file_too_large or message.file is None:
        return Outcome(REFUSED, TOO_LARGE)
    user, needs_ghost = _author(db, message)
    try:
        crud.check_structure(message.file.name, message.file.data)
        ghost = _ghost(db, message) if needs_ghost else None
        version = crud.add_version(
            db,
            user,
            schematic,
            data=message.file.data,
            filename=message.file.name,
            comment=_cut(message.text, MAX_COMMENT_LENGTH),
            ghost=ghost,
            discord_message_id=message.message_id,
        )
    except HTTPException as exc:
        db.rollback()
        logger.info("Forum version %s not imported: %s", message.message_id, exc.detail)
        if exc.status_code == 400 and "versions" in str(exc.detail):
            return Outcome(
                REFUSED,
                f"Ce schematic a déjà {crud.MAX_VERSIONS} versions, le maximum.",
            )
        if exc.status_code == 400:
            return Outcome(REFUSED, _unreadable(message.file))
        return Outcome(REFUSED, "Le site n'a pas pu enregistrer cette version.")
    return Outcome(
        VERSION,
        f"Version {version.number} ajoutée sur le site : "
        f"{_link(site_url, schematic.schematic_id)}",
        schematic.schematic_id,
    )


def update_post(
    db: Session,
    forum: str,
    thread_id: str,
    *,
    title: Optional[str] = None,
    tags: Optional[list[str]] = None,
    description: Optional[str] = None,
    description_set: bool = False,
) -> Outcome:
    """The post's title, tags or first message changed on Discord."""
    if forum != forum_id(db):
        return Outcome(IGNORED)
    schematic = schematic_of_thread(db, forum, thread_id)
    if schematic is None or schematic.origin != crud.ORIGIN_DISCORD:
        return Outcome(IGNORED)  # one of the site's: changed on the site
    crud.update_schematic(
        db,
        schematic,
        title=_title(title) if title is not None else None,
        description=_cut(description, DESCRIPTION_MAX),
        description_set=description_set,
        tags=_tags(tags) if tags is not None else None,
    )
    return Outcome(UPDATED, schematic_id=schematic.schematic_id)


def post_deleted(db: Session, forum: str, thread_id: str) -> Outcome:
    """A post deleted on Discord: its schematic is hidden (an admin can
    show it again); its next news open a new post."""
    schematic = schematic_of_thread(db, forum, thread_id)
    if schematic is None:
        return Outcome(IGNORED)
    crud.set_hidden(db, schematic, True)
    db.query(DiscordThread).filter(
        DiscordThread.thread_key == crud_discord.schematic_thread_key(schematic)
    ).delete(synchronize_session=False)
    db.commit()
    logger.info(
        "Schematic %s hidden: its forum post was deleted", schematic.schematic_id
    )
    return Outcome(HIDDEN, schematic_id=schematic.schematic_id)
