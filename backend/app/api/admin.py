"""The administration panel's API.

Each route asks for a capability (core/permissions.py). The audit trail is
for the whole staff, each member reading the part of their capabilities.
"""

from datetime import timedelta
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core import hash_password
from ..core.permissions import (ROLE_CAPABILITIES, ROOT_ROLE, Capability,
                                capabilities_of, require)
from ..crud import audit
from ..crud import discord as discord_crud
from ..crud import discord_avatar
from ..crud import faction as faction_crud
from ..crud.notification import notify
from ..database import (AddressCodeRequest, AuditLog, DiscordAccount, Faction,
                        GlobalRole, GlobalRoleName, Offer, Role, Schematic,
                        User, get_db)
from ..database.clock import utcnow
from ..misc import JoinRequestStatus, OfferStatus
from ..schemas import (AdminFactionOut, AdminPasswordReset, AdminUserOut,
                       AuditLogOut)
from .user import LEADER_ROLE_NAME, _in_a_real_faction, _send_to_no_faction

router = APIRouter(prefix="/admin", tags=["Administration"])

_accounts = require(Capability.MANAGE_ACCOUNTS)
_profiles = require(Capability.MODERATE_PROFILES)
_factions = require(Capability.APPROVE_FACTIONS)
# Anybody who holds a capability
_staff = require()


def _escape_like(text: str) -> str:
    return text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/audit", response_model=list[AuditLogOut])
def read_audit(
    action: Optional[str] = Query(None, max_length=40),
    target_type: Optional[str] = Query(None, max_length=20),
    category: Optional[GlobalRoleName] = Query(
        None, description="Only the actions of this role's category"
    ),
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    db: Session = Depends(get_db),
    staff: User = Depends(_staff),
):
    """The staff trail, newest first: everything with view_full_audit, else
    the actions of the caller's capabilities (crud/audit.AUDIT_SCOPES)."""
    query = db.query(AuditLog)
    held = capabilities_of(staff)
    if Capability.VIEW_FULL_AUDIT not in held:
        query = query.filter(AuditLog.action.in_(audit.visible_actions(held)))
    if category is not None:
        # The admin's own category: what no other category reads
        query = query.filter(
            AuditLog.action.in_(
                audit.root_actions()
                if category.value == ROOT_ROLE
                else audit.visible_actions(ROLE_CAPABILITIES[category.value])
            )
        )
    if action:
        query = query.filter(AuditLog.action == action)
    if target_type:
        query = query.filter(AuditLog.target_type == target_type)
    return query.order_by(AuditLog.log_id.desc()).offset(skip).limit(limit).all()


def _user_out(
    user: User,
    faction_names: dict,
    role_names: dict,
    discord_names: Optional[dict] = None,
) -> AdminUserOut:
    return AdminUserOut(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        faction_id=user.faction_id,
        faction_name=faction_names.get(user.faction_id),
        role_id=user.role_id,
        role_name=role_names.get(user.role_id),
        global_roles=user.global_role_names,
        discord_username=(discord_names or {}).get(user.user_id),
        has_password=user.has_password,
        created_at=user.created_at,
    )


@router.get("/users", response_model=list[AdminUserOut])
def search_users(
    q: Optional[str] = Query(None, max_length=60, description="Name or email"),
    role: Optional[str] = Query(None, max_length=30, description="A global role"),
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    db: Session = Depends(get_db),
    _: User = Depends(_accounts),
):
    """Accounts, by name or email, with their faction and global roles."""
    from ..database import GlobalRole

    query = db.query(User)
    if q and q.strip():
        pattern = f"%{_escape_like(q)}%"
        query = query.filter(
            User.username.ilike(pattern, escape="\\")
            | User.email.ilike(pattern, escape="\\")
        )
    if role:
        query = query.filter(
            User.user_id.in_(
                db.query(GlobalRole.user_id).filter(GlobalRole.role == role)
            )
        )
    users = query.order_by(User.username).offset(skip).limit(limit).all()

    faction_names = {
        fid: name
        for fid, name in db.query(Faction.faction_id, Faction.name).filter(
            Faction.faction_id.in_({u.faction_id for u in users if u.faction_id})
        )
    }
    role_names = {
        rid: name
        for rid, name in db.query(Role.role_id, Role.name).filter(
            Role.role_id.in_({u.role_id for u in users if u.role_id})
        )
    }
    discord_names = {
        uid: name
        for uid, name in db.query(
            DiscordAccount.user_id, DiscordAccount.discord_username
        ).filter(DiscordAccount.user_id.in_([u.user_id for u in users]))
    }
    return [_user_out(u, faction_names, role_names, discord_names) for u in users]


def _target_user(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.post("/users/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: int,
    body: AdminPasswordReset,
    db: Session = Depends(get_db),
    admin: User = Depends(_accounts),
):
    """Give an account a new password (the owner is told to change it)."""
    user = _target_user(db, user_id)
    user.hashed_password = hash_password(body.new_password)
    user.token_version = (user.token_version or 0) + 1  # signs them out
    audit.record(
        db, admin, audit.AuditAction.PASSWORD_RESET, "user", user.user_id, user.username
    )
    discord_crud.staff_alert(
        db,
        admin,
        "Mot de passe réinitialisé",
        f"{admin.username} a réinitialisé le mot de passe de {user.username}.",
    )
    notify(
        db,
        user.user_id,
        "password_reset",
        "Un administrateur a réinitialisé votre mot de passe : changez-le dès "
        "votre connexion.",
        "/parametres",
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/users/{user_id}/discord", status_code=status.HTTP_204_NO_CONTENT)
def unlink_discord(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(_accounts),
):
    """Unlink a player's Discord account (lost or stolen Discord account)."""
    user = _target_user(db, user_id)
    link = db.get(DiscordAccount, user.user_id)
    if link is None:
        raise HTTPException(status_code=404, detail="No Discord account linked")
    audit.record(
        db,
        admin,
        audit.AuditAction.DISCORD_UNLINKED,
        "user",
        user.user_id,
        user.username,
        link.discord_username,
    )
    db.delete(link)
    notify(
        db,
        user.user_id,
        "discord_account",
        "Un administrateur a délié le compte Discord de votre compte.",
        "/parametres",
    )
    db.commit()
    discord_avatar.forget(user.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/users/{user_id}/profile", status_code=status.HTTP_204_NO_CONTENT)
def clear_profile(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(_profiles),
):
    """Erase a player's declared Minecraft name and presentation (moderation)."""
    user = _target_user(db, user_id)
    if user.mc_username is None and user.bio is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    user.mc_username = None
    user.bio = None
    audit.record(
        db,
        admin,
        audit.AuditAction.PROFILE_CLEARED,
        "user",
        user.user_id,
        user.username,
    )
    notify(
        db,
        user.user_id,
        "profile_cleared",
        "Un administrateur a effacé le pseudo Minecraft et la présentation de "
        "votre profil.",
        "/parametres",
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/users/{user_id}/detach", response_model=AdminUserOut)
def remove_from_faction(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(_accounts),
):
    """Send somebody back to "Sans Faction". A leader must hand over first."""
    user = _target_user(db, user_id)
    if not _in_a_real_faction(user):
        raise HTTPException(
            status_code=400, detail="This user doesn't belong to a faction"
        )
    if user.role and user.role.name == LEADER_ROLE_NAME:
        raise HTTPException(
            status_code=409,
            detail="A faction leader must hand the leadership over first",
        )
    old_faction = user.faction.name
    _send_to_no_faction(db, user)
    audit.record(
        db,
        admin,
        audit.AuditAction.USER_REMOVED_FROM_FACTION,
        "user",
        user.user_id,
        user.username,
        f"Retiré de {old_faction}",
    )
    notify(
        db,
        user.user_id,
        "kicked",
        f"Un administrateur vous a retiré de la faction {old_faction}.",
    )
    db.commit()
    db.refresh(user)
    faction_names = {user.faction_id: user.faction.name if user.faction else None}
    role_names = {user.role_id: user.role.name if user.role else None}
    return _user_out(user, faction_names, role_names)


@router.get("/factions", response_model=list[AdminFactionOut])
def list_all_factions(
    state: str = Query("all", pattern="^(all|pending|approved|archived)$"),
    q: Optional[str] = Query(None, max_length=100),
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    db: Session = Depends(get_db),
    _: User = Depends(_factions),
):
    """Every faction, archived ones included, to approve or review them."""
    query = db.query(Faction)
    if state == "archived":
        query = query.filter(Faction.deleted_at.isnot(None))
    else:
        query = query.filter(Faction.deleted_at.is_(None))
        if state == "pending":
            query = query.filter(Faction.is_approved.is_(False))
        elif state == "approved":
            query = query.filter(Faction.is_approved.is_(True))
    if q and q.strip():
        query = query.filter(Faction.name.ilike(f"%{_escape_like(q)}%", escape="\\"))
    factions = query.order_by(Faction.name).offset(skip).limit(limit).all()
    counts = faction_crud.count_members(db)
    return [
        AdminFactionOut(
            faction_id=f.faction_id,
            name=f.name,
            is_approved=bool(f.is_approved),
            requires_approval=f.requires_approval,
            member_count=counts.get(f.faction_id, 0),
            created_at=f.created_at,
            deleted_at=f.deleted_at,
            color=f.color,
            emblem_url=f.emblem_url,
        )
        for f in factions
    ]


class AdminOverview(BaseModel):
    """What the panel shows first: the size of things, and what needs doing."""

    users: int
    staff: int
    factions: int
    factions_pending: int
    address_requests_pending: int
    offers_open: int
    schematics: int
    audit_last_week: int


@router.get("/overview", response_model=AdminOverview)
def overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff),
):
    def count(column, *conditions) -> int:
        return db.query(func.count(column)).filter(*conditions).scalar() or 0

    real_faction = (
        Faction.deleted_at.is_(None),
        Faction.name != faction_crud.NO_FACTION_NAME,
    )
    return AdminOverview(
        users=count(User.user_id),
        staff=db.query(func.count(func.distinct(GlobalRole.user_id))).scalar() or 0,
        factions=count(
            Faction.faction_id, Faction.is_approved.is_(True), *real_faction
        ),
        factions_pending=count(
            Faction.faction_id, Faction.is_approved.is_(False), *real_faction
        ),
        address_requests_pending=count(
            AddressCodeRequest.request_id,
            AddressCodeRequest.status == JoinRequestStatus.PENDING.value,
        ),
        offers_open=count(Offer.offer_id, Offer.status == OfferStatus.OPEN),
        schematics=count(Schematic.schematic_id),
        audit_last_week=count(
            AuditLog.log_id, AuditLog.created_at >= utcnow() - timedelta(days=7)
        ),
    )
