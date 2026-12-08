from datetime import datetime
from typing import Optional

from sqlalchemy import (Boolean, DateTime, ForeignKey, Integer, LargeBinary,
                        String, Text)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import expression

from ..clock import utcnow
from ..database import Base


class Faction(Base):
    """
    Represents a faction in the system, which can have users, roles, and offers.
    """

    __tablename__ = "factions"

    faction_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # The currency this faction uses (at most one), and whether it issues it
    currency_link = relationship(
        "CurrencyFaction",
        back_populates="faction",
        uselist=False,
        passive_deletes=True,
    )
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False)

    # False: anybody may join (as a member). True: only through a join request
    # that a member with handle_members accepts.
    requires_approval: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=expression.false(), nullable=False
    )

    # "#rrggbb": the faction's colour, also the default of its territories
    color: Mapped[Optional[str]] = mapped_column(String(7), nullable=True)

    # The emblem image is in faction_emblems (kept out of every faction
    # query). This random token changes with each new image, so its address
    # changes too and browsers may cache it; None: no emblem.
    emblem_token: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )

    # Set when the leader deletes the faction: the row stays (offers and
    # transactions refer to it) but the faction is out of every listing.
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    roles = relationship(
        "Role",
        back_populates="faction",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    users = relationship("User", back_populates="faction", passive_deletes=True)

    join_requests = relationship(
        "JoinRequest", back_populates="faction", passive_deletes=True
    )

    offers = relationship(
        "Offer",
        back_populates="faction",
        foreign_keys="[Offer.faction_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    accepted_offers = relationship(
        "Offer",
        back_populates="accepted_by_faction_obj",
        foreign_keys="[Offer.accepted_by_faction_id]",
    )

    @property
    def emblem_url(self) -> Optional[str]:
        if not self.emblem_token:
            return None
        return f"/factions/emblem/{self.faction_id}?v={self.emblem_token}"

    @property
    def currency(self):
        """The currency this faction uses, or None."""
        return self.currency_link.currency if self.currency_link else None

    def __repr__(self) -> str:
        currency_name = self.currency.name if self.currency else "No currency"
        return f"<Faction(id={self.faction_id}, name={self.name}, currency={currency_name})>"

    def __str__(self) -> str:
        return self.name


class FactionEmblem(Base):
    """A faction's emblem: an image checked by its content (PNG, JPEG or
    WebP), stored in the database so that backups and restores carry it."""

    __tablename__ = "faction_emblems"

    faction_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("factions.faction_id", ondelete="CASCADE"),
        primary_key=True,
    )
    media_type: Mapped[str] = mapped_column(String(20), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
