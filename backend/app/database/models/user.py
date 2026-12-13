from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..clock import utcnow
from ..database import Base
from .global_role import GlobalRole, GlobalRoleName


class User(Base):
    """
    SQLAlchemy User model representing a user in the system.
    """

    __tablename__ = "users"
    __table_args__ = (Index("ix_users_username_email", "username", "email"),)

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    email: Mapped[str] = mapped_column(String(120), unique=True, nullable=True)
    # None for an account created with Discord, until a password is set
    hashed_password: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # Declared by the player, never checked against the game: a label only
    mc_username: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    # Short presentation shown on the public profile
    bio: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Bumped when the password changes: tokens issued before are refused
    token_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    faction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("factions.faction_id"), nullable=True
    )
    faction = relationship("Faction", back_populates="users")

    role_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("roles.role_id"), nullable=True
    )
    role = relationship("Role", back_populates="users")

    offers = relationship(
        "Offer",
        back_populates="user",
        foreign_keys="[Offer.user_id]",
    )

    accepted_offers = relationship(
        "Offer",
        back_populates="accepted_by_user_obj",
        foreign_keys="[Offer.accepted_by_user_id]",
    )

    # Server-wide roles (admin, train admin...), see GlobalRole
    global_roles = relationship(
        "GlobalRole",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def has_password(self) -> bool:
        return self.hashed_password is not None

    @property
    def faction_approved(self) -> bool:
        """Whether the user's faction is approved by the staff (True without
        a faction): an unapproved faction can't act on the economy yet."""
        return self.faction is None or bool(self.faction.is_approved)

    @property
    def global_role_names(self) -> list[str]:
        return sorted(r.role for r in self.global_roles)

    @property
    def capability_names(self) -> list[str]:
        """What the server-wide roles allow (core/permissions.py)."""
        from ...core.permissions import capabilities_of

        return sorted(c.value for c in capabilities_of(self))

    def has_global_role(self, role: str) -> bool:
        return any(r.role == role for r in self.global_roles)

    def add_global_role(self, role: str) -> None:
        if not self.has_global_role(role):
            self.global_roles.append(GlobalRole(role=role))

    def remove_global_role(self, role: str) -> None:
        for held in [r for r in self.global_roles if r.role == role]:
            self.global_roles.remove(held)

    @property
    def is_admin(self) -> bool:
        return self.has_global_role(GlobalRoleName.ADMIN.value)

    @is_admin.setter
    def is_admin(self, value: bool) -> None:
        if value:
            self.add_global_role(GlobalRoleName.ADMIN.value)
        else:
            self.remove_global_role(GlobalRoleName.ADMIN.value)

    def __repr__(self) -> str:
        return f"<User(username={self.username}, email={self.email}, faction={self.faction_id})>"

    def __str__(self) -> str:
        return f"User: {self.username} ({self.email})"
