"""The Discord settings.

The site's feeds and the faction channels are for the discord admins (and
them only: being an admin is not enough, the role is handed out like the
others); the page is in the administration panel (/admin?onglet=discord).

Whether a faction's announcements are posted on its channel is up to those
who write them (crud/announcement.py), on the faction's page.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..core import get_current_user, require_global_role
from ..core.bot_auth import new_key
from ..crud import announcement as announcement_crud
from ..crud import audit
from ..crud import discord as crud
from ..crud import faction as faction_crud
from ..database import (DiscordFactionChannel, DiscordFeed, DiscordFeedChannel,
                        Faction, GlobalRoleName, User, get_db)
from ..misc import check_faction_approved
from ..schemas import (DiscordBotKeyOut, DiscordBotOut, DiscordChannelOut,
                       DiscordFactionChannelOut, DiscordFactionChannelUpdate,
                       DiscordFactionEnabled, DiscordFactionJournal,
                       DiscordFailureOut, DiscordFeedOut, DiscordFeedUpdate,
                       DiscordJournalGroup, DiscordSettingsOut)

router = APIRouter(prefix="/discord", tags=["Discord"])

DISCORD_ADMIN = GlobalRoleName.DISCORD_ADMIN.value
_discord_admin = require_global_role(DISCORD_ADMIN)
_admin = require_global_role(GlobalRoleName.ADMIN.value)


def _channel_names(db: Session) -> dict[str, str]:
    return {c.channel_id: c.name for c in crud.guild_channels(db)}


def _faction_or_404(db: Session, faction_id: int) -> Faction:
    faction = db.get(Faction, faction_id)
    if (
        faction is None
        or faction.deleted_at is not None
        or faction.name == faction_crud.NO_FACTION_NAME
    ):
        raise HTTPException(status_code=404, detail="Faction not found")
    return faction


def _faction_out(
    db: Session, faction: Faction, names: dict[str, str]
) -> DiscordFactionChannelOut:
    row = db.get(DiscordFactionChannel, faction.faction_id)
    updated_by = (
        db.get(User, row.updated_by_user_id) if row and row.updated_by_user_id else None
    )
    return DiscordFactionChannelOut(
        faction_id=faction.faction_id,
        faction_name=faction.name,
        channel_id=row.channel_id if row else None,
        channel_name=names.get(row.channel_id) if row and row.channel_id else None,
        enabled=bool(row and row.enabled),
        journal_groups=list(row.journal_groups or []) if row else [],
        journal_choices=[
            DiscordJournalGroup(group=g, label=label)
            for g, label in crud.journal_choices()
        ],
        updated_at=row.updated_at if row else None,
        updated_by=updated_by.username if updated_by else None,
    )


def _check_faction_rights(user: User, faction_id: int) -> None:
    """Who writes the faction's announcements (or an admin), and the
    discord admins."""
    if user.has_global_role(DISCORD_ADMIN):
        return
    announcement_crud.check_can_manage(user, faction_id)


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
    names = _channel_names(db)
    bot, running = crud.bot_status(db)
    counts = crud.outbox_counts(db)
    return DiscordSettingsOut(
        bot=DiscordBotOut(
            running=running,
            guild_name=bot.guild_name if bot else None,
            last_seen_at=bot.last_seen_at if bot else None,
            key_created_at=bot.api_key_created_at if bot else None,
        ),
        feeds=[_feed_out(db, feed, names) for feed in DiscordFeed],
        factions=[
            _faction_out(db, faction, names)
            for faction in db.query(Faction)
            .filter(
                Faction.deleted_at.is_(None),
                Faction.is_approved.is_(True),
                Faction.name != faction_crud.NO_FACTION_NAME,
            )
            .order_by(Faction.name)
        ],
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


@router.post("/bot-key", response_model=DiscordBotKeyOut)
def generate_bot_key(
    db: Session = Depends(get_db), current_user: User = Depends(_admin)
):
    """A new key for the bot's settings (shown once); the previous one stops
    working at once. For admins: the key lets the bot act on the site, from
    the server itself only."""
    key = new_key(db)
    audit.record(
        db,
        current_user,
        audit.AuditAction.DISCORD_BOT_KEY_CHANGED,
        "discord",
        None,
        "Bot Discord",
        "Nouvelle clé du bot",
    )
    db.commit()
    return DiscordBotKeyOut(key=key)


@router.put("/feeds/{feed}", response_model=DiscordFeedOut)
def update_feed(
    feed: DiscordFeed,
    body: DiscordFeedUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(_discord_admin),
):
    """Choose the channel of a feed, switch it on or off."""
    row = crud.set_feed(db, feed, body.channel_id, body.enabled, admin)
    names = _channel_names(db)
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


@router.put("/factions/{faction_id}/channel", response_model=DiscordFactionChannelOut)
def update_faction_channel(
    faction_id: int,
    body: DiscordFactionChannelUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(_discord_admin),
):
    """Give a faction its announcement channel, or take it back. Posting
    stays off until the faction switches it on."""
    faction = _faction_or_404(db, faction_id)
    if body.channel_id:
        check_faction_approved(faction)
    row = crud.set_faction_channel(db, faction, body.channel_id, admin)
    names = _channel_names(db)
    audit.record(
        db,
        admin,
        audit.AuditAction.DISCORD_FACTION_CHANNEL_CHANGED,
        "discord",
        None,
        faction.name,
        f"#{names[row.channel_id]}" if row.channel_id else "Salon retiré",
    )
    db.commit()
    return _faction_out(db, faction, names)


@router.get("/factions/{faction_id}", response_model=DiscordFactionChannelOut)
def read_faction_channel(
    faction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The channel of a faction's announcements, for those who write them."""
    faction = _faction_or_404(db, faction_id)
    _check_faction_rights(current_user, faction_id)
    return _faction_out(db, faction, _channel_names(db))


@router.put("/factions/{faction_id}/enabled", response_model=DiscordFactionChannelOut)
def switch_faction_channel(
    faction_id: int,
    body: DiscordFactionEnabled,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Post the faction's next announcements on its channel, or stop."""
    faction = _faction_or_404(db, faction_id)
    _check_faction_rights(current_user, faction_id)
    if body.enabled:
        check_faction_approved(faction)
    crud.set_faction_enabled(db, faction, body.enabled, current_user)
    if not announcement_crud.is_faction_announcer(current_user, faction_id):
        # Staff acting for the faction
        audit.record(
            db,
            current_user,
            audit.AuditAction.DISCORD_FACTION_CHANNEL_CHANGED,
            "discord",
            None,
            faction.name,
            "Publication activée" if body.enabled else "Publication désactivée",
        )
    db.commit()
    return _faction_out(db, faction, _channel_names(db))


@router.put("/factions/{faction_id}/journal", response_model=DiscordFactionChannelOut)
def set_faction_journal(
    faction_id: int,
    body: DiscordFactionJournal,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Post groups of the faction's activity feed on its channel, or stop."""
    faction = _faction_or_404(db, faction_id)
    _check_faction_rights(current_user, faction_id)
    if body.groups:
        check_faction_approved(faction)
    row = crud.set_faction_journal(db, faction, body.groups, body.private, current_user)
    if not announcement_crud.is_faction_announcer(current_user, faction_id):
        # Staff acting for the faction (switching off only)
        audit.record(
            db,
            current_user,
            audit.AuditAction.DISCORD_FACTION_CHANNEL_CHANGED,
            "discord",
            None,
            faction.name,
            "Journal : " + (", ".join(row.journal_groups) or "désactivé"),
        )
    db.commit()
    return _faction_out(db, faction, _channel_names(db))


@router.post("/factions/{faction_id}/test", status_code=status.HTTP_202_ACCEPTED)
def send_faction_test(
    faction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Post a test message on the faction's channel (even if posting is off)."""
    faction = _faction_or_404(db, faction_id)
    _check_faction_rights(current_user, faction_id)
    check_faction_approved(faction)
    crud.post_faction_test_message(db, faction, current_user)
    db.commit()
    return {"detail": "Queued"}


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
