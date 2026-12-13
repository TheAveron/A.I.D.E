"""The staff audit trail.

`record` never commits: an entry belongs to the transaction of the action it
reports, so it exists exactly when the action does.
"""

from enum import Enum
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from ..core.permissions import Capability
from ..database import AuditLog, User


class AuditAction(str, Enum):
    ROLE_GRANTED = "role_granted"
    ROLE_REVOKED = "role_revoked"
    PASSWORD_RESET = "password_reset"
    USER_REMOVED_FROM_FACTION = "user_removed_from_faction"
    PROFILE_CLEARED = "profile_cleared"
    DISCORD_UNLINKED = "discord_unlinked"
    FACTION_APPROVED = "faction_approved"
    FACTION_UNAPPROVED = "faction_unapproved"
    FACTION_DELETED = "faction_deleted"
    FACTION_EMBLEM_REMOVED = "faction_emblem_removed"
    # The market
    OFFER_CANCELLED = "offer_cancelled"
    TRANSACTION_CANCELLED = "transaction_cancelled"
    CURRENCY_CREATED = "currency_created"
    CURRENCY_CHANGED = "currency_changed"
    CURRENCY_DELETED = "currency_deleted"
    # Money admins acting on currencies their faction does not issue
    CURRENCY_FACTION_ADDED = "currency_faction_added"
    CURRENCY_FACTION_REMOVED = "currency_faction_removed"
    CURRENCY_ISSUER_CHANGED = "currency_issuer_changed"
    # Admins acting on the territories and markers of others
    TERRITORY_CHANGED = "territory_changed"
    TERRITORY_DELETED = "territory_deleted"
    MARKER_CHANGED = "marker_changed"
    MARKER_DELETED = "marker_deleted"
    # Train admins acting on what belongs to somebody else
    TRAIN_CHANGED = "train_changed"
    TRAIN_RETIRED = "train_retired"
    TRAIN_RESTORED = "train_restored"
    LINE_CHANGED = "line_changed"
    LINE_DELETED = "line_deleted"
    LINE_NOTICE_CHANGED = "line_notice_changed"
    STATION_CHANGED = "station_changed"
    STATION_DELETED = "station_deleted"
    STATION_TRANSFERRED = "station_transferred"
    # Admins acting on the announcements of a faction
    ANNOUNCEMENT_CHANGED = "announcement_changed"
    ANNOUNCEMENT_DELETED = "announcement_deleted"
    # ... and on the events a faction organises
    EVENT_CHANGED = "event_changed"
    # Schematics (a gallery of their own, not part of the network): train
    # admins reviewing them against the railway standards, admins changing
    # or deleting those of others
    SCHEMATIC_COMPLIANCE = "schematic_compliance"
    SCHEMATIC_CHANGED = "schematic_changed"
    SCHEMATIC_DELETED = "schematic_deleted"
    # Discord admins choosing where the site posts
    DISCORD_FEED_CHANGED = "discord_feed_changed"
    DISCORD_FACTION_CHANNEL_CHANGED = "discord_faction_channel_changed"
    DISCORD_BOT_KEY_CHANGED = "discord_bot_key_changed"
    # The package address registry, written by admins only
    ADDRESS_CODE_CHANGED = "address_code_changed"
    ADDRESS_CODE_FREED = "address_code_freed"
    ADDRESS_CODE_REFUSED = "address_code_refused"


A = AuditAction

# What each capability lets its holder read in the trail, for somebody
# without view_full_audit (who reads everything, including what no scope
# lists: roles, passwords, accounts, deleted factions).
AUDIT_SCOPES: dict[Capability, frozenset[AuditAction]] = {
    Capability.APPROVE_FACTIONS: frozenset({A.FACTION_APPROVED, A.FACTION_UNAPPROVED}),
    Capability.MODERATE_MARKET: frozenset({A.OFFER_CANCELLED, A.TRANSACTION_CANCELLED}),
    Capability.MANAGE_CURRENCIES: frozenset(
        {
            A.CURRENCY_CREATED,
            A.CURRENCY_CHANGED,
            A.CURRENCY_DELETED,
            A.CURRENCY_FACTION_ADDED,
            A.CURRENCY_FACTION_REMOVED,
            A.CURRENCY_ISSUER_CHANGED,
        }
    ),
    Capability.MANAGE_NETWORK: frozenset(
        {
            A.TRAIN_CHANGED,
            A.TRAIN_RETIRED,
            A.TRAIN_RESTORED,
            A.LINE_CHANGED,
            A.LINE_DELETED,
            A.LINE_NOTICE_CHANGED,
            A.STATION_CHANGED,
            A.STATION_DELETED,
            A.STATION_TRANSFERRED,
        }
    ),
    Capability.MANAGE_ADDRESS_CODES: frozenset(
        {A.ADDRESS_CODE_CHANGED, A.ADDRESS_CODE_FREED, A.ADDRESS_CODE_REFUSED}
    ),
    Capability.REVIEW_SCHEMATICS: frozenset({A.SCHEMATIC_COMPLIANCE}),
    Capability.MANAGE_ANNOUNCEMENTS: frozenset(
        {A.ANNOUNCEMENT_CHANGED, A.ANNOUNCEMENT_DELETED, A.EVENT_CHANGED}
    ),
    Capability.MANAGE_MAP: frozenset(
        {A.TERRITORY_CHANGED, A.TERRITORY_DELETED, A.MARKER_CHANGED, A.MARKER_DELETED}
    ),
    Capability.MODERATE_SCHEMATICS: frozenset(
        {A.SCHEMATIC_CHANGED, A.SCHEMATIC_DELETED}
    ),
    Capability.MODERATE_PROFILES: frozenset(
        {A.PROFILE_CLEARED, A.FACTION_EMBLEM_REMOVED}
    ),
    Capability.MANAGE_DISCORD: frozenset(
        {
            A.DISCORD_FEED_CHANGED,
            A.DISCORD_FACTION_CHANNEL_CHANGED,
            A.DISCORD_BOT_KEY_CHANGED,
        }
    ),
}


def root_actions() -> list[str]:
    """The actions no category reads: roles, passwords, accounts..."""
    scoped = {a for actions in AUDIT_SCOPES.values() for a in actions}
    return sorted(a.value for a in AuditAction if a not in scoped)


def visible_actions(held: Iterable[Capability]) -> list[str]:
    """The actions that `held` capabilities may read in the trail."""
    actions: set[str] = set()
    for capability in held:
        actions |= {a.value for a in AUDIT_SCOPES.get(capability, ())}
    return sorted(actions)


def record(
    db: Session,
    actor: User,
    action: AuditAction,
    target_type: str,
    target_id: Optional[int] = None,
    target_name: Optional[str] = None,
    detail: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor.user_id,
        actor_name=actor.username[:50],
        action=action.value,
        target_type=target_type,
        target_id=target_id,
        target_name=target_name[:100] if target_name else None,
        detail=detail[:300] if detail else None,
    )
    db.add(entry)
    return entry
