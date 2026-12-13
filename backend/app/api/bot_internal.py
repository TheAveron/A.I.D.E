"""The internal API of the Discord bot: reachable from the server itself
only, with the bot's key (core/bot_auth.py). The bot has no database access
of its own: everything it reads or writes goes through here.

Discord ids travel as text (they do not fit in a JavaScript number).

The slash commands and buttons go through POST /commands/<name>, with the
Discord id of whoever clicked: the site acts with the rights of the account
linked to it (discord_commands.py).
"""

import base64
import binascii
from typing import Annotated, Any, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, StringConstraints, ValidationError
from sqlalchemy.orm import Session

from .. import discord_commands
from ..core import settings
from ..core.bot_auth import require_bot
from ..crud import discord as crud_discord
from ..crud import discord_avatar
from ..crud import discord_bot as crud
from ..crud import schematic_discord as forum
from ..database import DiscordAccount, get_db

router = APIRouter(
    prefix="/internal/bot",
    tags=["Internal"],
    dependencies=[Depends(require_bot)],
    include_in_schema=False,
)

Snowflake = Field(..., pattern=r"^\d{1,20}$")


class StatusIn(BaseModel):
    instance_id: str = Field(..., min_length=8, max_length=64)
    guild_id: Optional[str] = Field(None, pattern=r"^\d{1,20}$")
    guild_name: Optional[str] = Field(None, max_length=200)


class StatusOut(BaseModel):
    # Where to say that the site stopped answering
    site_status_channel_id: Optional[str]
    # The forum whose posts become schematics (None: not set up, or off)
    schematics_forum_id: Optional[str] = None


class StoppedIn(BaseModel):
    instance_id: str = Field(..., min_length=8, max_length=64)


class FailedIn(BaseModel):
    error: str = Field(..., max_length=2000)
    permanent: bool


class FailedOut(BaseModel):
    status: str


class ChannelIn(BaseModel):
    channel_id: str = Snowflake
    name: str = Field(..., max_length=200)
    category: Optional[str] = Field(None, max_length=200)
    position: int
    can_post: bool
    kind: str = Field("text", pattern=r"^(text|forum)$")


class ThreadOut(BaseModel):
    thread_id: Optional[str]


class ThreadIn(BaseModel):
    channel_id: str = Snowflake
    thread_id: str = Snowflake


class BoardIn(BaseModel):
    channel_id: str = Snowflake
    message_id: str = Snowflake
    content_hash: str = Field(..., pattern=r"^[0-9a-f]{64}$")


class EventIn(BaseModel):
    discord_event_id: Optional[str] = Field(None, pattern=r"^\d{1,20}$")
    digest: Optional[str] = Field(None, pattern=r"^[0-9a-f]{64}$")


@router.post("/status", response_model=StatusOut)
def report_status(body: StatusIn, db: Session = Depends(get_db)):
    """The bot is running (every minute); 409 for a second bot."""
    try:
        crud.report_status(db, body.instance_id, body.guild_id, body.guild_name)
    except crud.OtherInstance:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another bot is already running",
        )
    db.commit()
    return StatusOut(
        site_status_channel_id=crud.site_status_channel(db),
        schematics_forum_id=forum.forum_id(db),
    )


@router.post("/stopped", status_code=status.HTTP_204_NO_CONTENT)
def stopped(body: StoppedIn, db: Session = Depends(get_db)):
    crud.stopped(db, body.instance_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/outbox")
def due_messages(
    limit: int = Query(crud.BATCH, ge=1, le=100), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    return crud.due_messages(db, limit)


@router.post("/outbox/{outbox_id}/sent", status_code=status.HTTP_204_NO_CONTENT)
def mark_sent(outbox_id: int, db: Session = Depends(get_db)):
    crud.mark_sent(db, outbox_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/outbox/{outbox_id}/failed", response_model=FailedOut)
def mark_failed(outbox_id: int, body: FailedIn, db: Session = Depends(get_db)):
    state = crud.mark_failed(db, outbox_id, body.error, body.permanent)
    db.commit()
    return FailedOut(status=state)


@router.put("/channels", status_code=status.HTTP_204_NO_CONTENT)
def sync_channels(body: list[ChannelIn], db: Session = Depends(get_db)):
    crud.sync_channels(db, [crud.SeenChannel(**c.model_dump()) for c in body])
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/threads/{key}", response_model=ThreadOut)
def thread_of(
    key: str,
    channel_id: str = Query(..., pattern=r"^\d{1,20}$"),
    db: Session = Depends(get_db),
):
    return ThreadOut(thread_id=crud.thread_of(db, key[:60], channel_id))


@router.put("/threads/{key}", status_code=status.HTTP_204_NO_CONTENT)
def save_thread(key: str, body: ThreadIn, db: Session = Depends(get_db)):
    crud.save_thread(db, key[:60], body.channel_id, body.thread_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/board")
def board(db: Session = Depends(get_db)) -> dict[str, Any]:
    return crud.board_target(db)


@router.put("/board", status_code=status.HTTP_204_NO_CONTENT)
def save_board(body: BoardIn, db: Session = Depends(get_db)):
    crud.save_board(db, body.channel_id, body.message_id, body.content_hash)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/board", status_code=status.HTTP_204_NO_CONTENT)
def forget_board(db: Session = Depends(get_db)):
    crud.forget_board(db)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/events/reminders")
def queue_reminders(db: Session = Depends(get_db)) -> dict[str, int]:
    """Remind the events channel of what starts within the hour."""
    return {"reminded": crud_discord.queue_event_reminders(db)}


@router.get("/events")
def event_changes(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return crud.event_changes(db, settings.SITE_URL)


@router.put("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def save_event(event_id: int, body: EventIn, db: Session = Depends(get_db)):
    crud.save_event(db, event_id, body.discord_event_id, body.digest)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Arguments of a command: plain values, or one level of them (an offer's
# draft). 4000: the longest text a Discord form sends.
_Text = Annotated[str, StringConstraints(max_length=4000)]
_Value = Union[None, bool, int, float, _Text]


class CommandIn(BaseModel):
    # Who ran the command, clicked the button or typed in the field
    discord_id: Optional[str] = Field(None, pattern=r"^\d{1,20}$")
    args: dict[str, Union[_Value, dict[str, _Value]]] = Field(
        default_factory=dict, max_length=10
    )


@router.post("/commands/{name}")
def run_command(
    name: str, body: CommandIn, db: Session = Depends(get_db)
) -> dict[str, Any]:
    """What a slash command, a button or an autocompletion answers."""
    discord_id = int(body.discord_id) if body.discord_id else None
    try:
        result = discord_commands.run(db, name, discord_id, body.args)
    except discord_commands.UnknownCommand:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown command")
    except (ValidationError, discord_commands.BadArguments):
        raise HTTPException(422, "Invalid command arguments")
    return {"result": result}


class AvatarIn(BaseModel):
    discord_id: str = Snowflake
    # The hash of the profile picture, None for Discord's default one
    avatar: Optional[str] = Field(None, pattern=r"^(a_)?[0-9a-f]{32}$")


@router.post("/avatars")
def update_avatar(body: AvatarIn, db: Session = Depends(get_db)) -> dict[str, bool]:
    """The profile picture Discord showed in an interaction of this player
    (a command or a button): the bot sees no other change of picture."""
    account = (
        db.query(DiscordAccount)
        .filter(DiscordAccount.discord_id == body.discord_id)
        .first()
    )
    changed = account is not None and discord_avatar.update(account, body.avatar)
    if changed:
        db.commit()
    return {"updated": changed}


# The schematics forum (crud/schematic_discord.py): what the bot saw there.
# Files travel in base64: a .nbt of 5 MB at most, an image of 2 MB.
_B64_NBT_MAX = 4 * (5 * 1024 * 1024) // 3 + 8
_B64_IMAGE_MAX = 4 * (2 * 1024 * 1024) // 3 + 8


class ForumFileIn(BaseModel):
    name: str = Field(..., max_length=255)
    data: str = Field(..., max_length=_B64_NBT_MAX)


class ForumImageIn(BaseModel):
    name: str = Field(..., max_length=255)
    data: str = Field(..., max_length=_B64_IMAGE_MAX)


class ForumMessageIn(BaseModel):
    forum_id: str = Snowflake
    thread_id: str = Snowflake
    message_id: str = Snowflake
    thread_owner_id: Optional[str] = Field(None, pattern=r"^\d{1,20}$")
    author_id: str = Snowflake
    author_name: str = Field(..., max_length=100)
    thread_title: str = Field(..., max_length=100)
    thread_tags: list[Annotated[str, StringConstraints(max_length=50)]] = Field(
        default_factory=list, max_length=20
    )
    starter_text: Optional[str] = Field(None, max_length=4000)
    text: Optional[str] = Field(None, max_length=4000)
    file: Optional[ForumFileIn] = None
    file_too_large: bool = False
    preview: Optional[ForumImageIn] = None


class ForumPostIn(BaseModel):
    """What changed in a post: only the fields sent."""

    forum_id: str = Snowflake
    title: Optional[str] = Field(None, max_length=100)
    tags: Optional[list[Annotated[str, StringConstraints(max_length=50)]]] = Field(
        None, max_length=20
    )
    description: Optional[str] = Field(None, max_length=4000)


class ForumOut(BaseModel):
    status: str
    reply: Optional[str] = None
    schematic_id: Optional[int] = None


def _decode(data: str) -> bytes:
    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "Invalid file data")


def _forum_file(file) -> Optional[forum.ForumFile]:
    return forum.ForumFile(file.name, _decode(file.data)) if file else None


@router.post("/forum/messages", response_model=ForumOut)
def forum_message(body: ForumMessageIn, db: Session = Depends(get_db)):
    """A message of the schematics forum with a .nbt file, or the first
    message of a post."""
    message = forum.ForumMessage(
        forum_id=body.forum_id,
        thread_id=body.thread_id,
        message_id=body.message_id,
        thread_owner_id=body.thread_owner_id,
        author_id=body.author_id,
        author_name=body.author_name,
        thread_title=body.thread_title,
        thread_tags=list(body.thread_tags),
        starter_text=body.starter_text,
        text=body.text,
        file=_forum_file(body.file),
        file_too_large=body.file_too_large,
        preview=_forum_file(body.preview),
    )
    outcome = forum.import_message(db, message, settings.SITE_URL)
    return ForumOut(**outcome.__dict__)


@router.patch("/forum/posts/{thread_id}", response_model=ForumOut)
def forum_post_changed(
    thread_id: str, body: ForumPostIn, db: Session = Depends(get_db)
):
    if not thread_id.isdigit() or len(thread_id) > 20:
        raise HTTPException(422, "Invalid thread id")
    fields = body.model_fields_set
    outcome = forum.update_post(
        db,
        body.forum_id,
        thread_id,
        title=body.title if "title" in fields else None,
        tags=list(body.tags) if body.tags is not None else None,
        description=body.description,
        description_set="description" in fields,
    )
    return ForumOut(**outcome.__dict__)


@router.delete("/forum/posts/{thread_id}", response_model=ForumOut)
def forum_post_deleted(
    thread_id: str,
    forum_id: str = Query(..., pattern=r"^\d{1,20}$"),
    db: Session = Depends(get_db),
):
    if not thread_id.isdigit() or len(thread_id) > 20:
        raise HTTPException(422, "Invalid thread id")
    outcome = forum.post_deleted(db, forum_id, thread_id)
    return ForumOut(**outcome.__dict__)
