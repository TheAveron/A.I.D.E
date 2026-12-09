"""The Discord settings, for the discord admins (and them only: being an
admin is not enough, the role is handed out like the others).

The page is in the administration panel (/admin?onglet=discord).
"""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ..core import require_global_role
from ..crud import audit
from ..crud import discord as crud
from ..database import (DiscordFeed, DiscordFeedChannel, GlobalRoleName, User,
                        get_db)
from ..schemas import (DiscordBotOut, DiscordChannelOut, DiscordFailureOut,
                       DiscordFeedOut, DiscordFeedUpdate, DiscordSettingsOut)

router = APIRouter(prefix="/discord", tags=["Discord"])

_discord_admin = require_global_role(GlobalRoleName.DISCORD_ADMIN.value)


def _feed_out(db: Session, feed: DiscordFeed, names: dict[str, str]) -> DiscordFeedOut:
    row = db.get(DiscordFeedChannel, feed.value)
    updated_by = (
        db.get(User, row.updated_by_user_id) if row and row.updated_by_user_id else None
    )
    return DiscordFeedOut(
        feed=feed,
        label=crud.FEED_LABELS[feed],
        channel_id=row.channel_id if row else None,
        channel_name=names.get(row.channel_id) if row and row.channel_id else None,
        enabled=bool(row and row.enabled),
        updated_at=row.updated_at if row else None,
        updated_by=updated_by.username if updated_by else None,
    )


@router.get("/settings", response_model=DiscordSettingsOut)
def read_settings(db: Session = Depends(get_db), _: User = Depends(_discord_admin)):
    """Everything the Discord tab shows: the bot, the feeds, the channels."""
    channels = crud.guild_channels(db)
    names = {c.channel_id: c.name for c in channels}
    bot, running = crud.bot_status(db)
    counts = crud.outbox_counts(db)
    return DiscordSettingsOut(
        bot=DiscordBotOut(
            running=running,
            guild_name=bot.guild_name if bot else None,
            last_seen_at=bot.last_seen_at if bot else None,
        ),
        feeds=[_feed_out(db, feed, names) for feed in DiscordFeed],
        channels=[DiscordChannelOut.model_validate(c) for c in channels],
        pending=counts["pending"],
        failed=counts["failed"],
        failures=[
            DiscordFailureOut(
                outbox_id=m.outbox_id,
                feed=m.feed,
                title=str(m.payload.get("title", "")),
                attempts=m.attempts,
                last_error=m.last_error,
                created_at=m.created_at,
            )
            for m in crud.failures(db)
        ],
    )


@router.put("/feeds/{feed}", response_model=DiscordFeedOut)
def update_feed(
    feed: DiscordFeed,
    body: DiscordFeedUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(_discord_admin),
):
    """Choose the channel of a feed, switch it on or off."""
    row = crud.set_feed(db, feed, body.channel_id, body.enabled, admin)
    names = {c.channel_id: c.name for c in crud.guild_channels(db)}
    where = f"#{names[row.channel_id]}" if row.channel_id else "aucun salon"
    audit.record(
        db,
        admin,
        audit.AuditAction.DISCORD_FEED_CHANGED,
        "discord",
        None,
        crud.FEED_LABELS[feed],
        f"{where}, {'activé' if row.enabled else 'désactivé'}",
    )
    db.commit()
    return _feed_out(db, feed, names)


@router.post("/feeds/{feed}/test", status_code=status.HTTP_202_ACCEPTED)
def send_test(
    feed: DiscordFeed,
    db: Session = Depends(get_db),
    admin: User = Depends(_discord_admin),
):
    """Post a test message on the channel of a feed (the bot sends it)."""
    crud.post_test_message(db, feed, admin)
    db.commit()
    return {"detail": "Queued"}


@router.post("/outbox/{outbox_id}/retry", status_code=status.HTTP_204_NO_CONTENT)
def retry_message(
    outbox_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_discord_admin),
):
    """Give a message the bot gave up on another chance."""
    crud.retry(db, outbox_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
