"""The internal API of the Discord bot: reachable from the server itself
only, with the bot's key (core/bot_auth.py). The bot has no database access
of its own: everything it reads or writes goes through here.

Discord ids travel as text (they do not fit in a JavaScript number).
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core import settings
from ..core.bot_auth import require_bot
from ..crud import discord as crud_discord
from ..crud import discord_bot as crud
from ..database import get_db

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
    return StatusOut(site_status_channel_id=crud.site_status_channel(db))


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
