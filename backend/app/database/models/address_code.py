from datetime import datetime
from typing import Optional

from sqlalchemy import (CheckConstraint, DateTime, ForeignKey, Index, Integer,
                        String, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..clock import utcnow
from ..database import Base


class AddressCode(Base):
    """A code of the package address registry (Create mod packages): every
    address of its holder starts with it ("06-*").

    A code points at a territory of the map or a project (a `city` marker),
    else at a faction, else only at a free holder name. `holder_name` and
    `place_name` keep what it pointed at when it was last saved, so a code
    whose territory was deleted still says whose it was.

    A retired code stays reserved: only an admin frees it (deletes the row)
    or gives it to somebody else by hand. Automatic numbering never takes a
    code that has a row here.
    """

    __tablename__ = "address_codes"
    __table_args__ = (
        CheckConstraint("code ~ '^[0-9]{2}$'", name="ck_address_code_format"),
        CheckConstraint(
            "(territory_id IS NULL) OR (marker_id IS NULL)",
            name="ck_address_code_one_place",
        ),
        # One code at a time per territory and per project
        Index(
            "uq_address_code_territory",
            "territory_id",
            unique=True,
            postgresql_where=text("territory_id IS NOT NULL AND retired_at IS NULL"),
        ),
        Index(
            "uq_address_code_marker",
            "marker_id",
            unique=True,
            postgresql_where=text("marker_id IS NOT NULL AND retired_at IS NULL"),
        ),
    )

    code_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(2), unique=True, nullable=False)

    territory_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("map_territories.territory_id", ondelete="SET NULL"),
        nullable=True,
    )
    territory = relationship("MapTerritory")
    marker_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("map_markers.marker_id", ondelete="SET NULL"),
        nullable=True,
    )
    marker = relationship("MapMarker")
    faction_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("factions.faction_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    faction = relationship("Faction")

    holder_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    place_name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    note: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    retired_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    @property
    def place(self):
        return self.territory or self.marker

    @property
    def place_kind(self) -> Optional[str]:
        if self.territory_id is not None:
            return "territory"
        if self.marker_id is not None:
            return "project"
        return None

    @property
    def map_name(self) -> Optional[str]:
        place = self.place
        return place.map_name if place else None

    @property
    def owner_faction_id(self) -> Optional[int]:
        """The faction whose code it is, through its place or directly."""
        place = self.place
        if place is not None:
            return place.faction_id
        return self.faction_id

    @property
    def owner_user_id(self) -> Optional[int]:
        place = self.place
        return place.user_id if place is not None else None

    @property
    def holder(self) -> Optional[str]:
        """Who holds it now; what was saved if its place or faction is gone."""
        place = self.place
        if place is not None and place.owner_name:
            return place.owner_name
        if self.faction is not None and self.faction.deleted_at is None:
            return self.faction.name
        return self.holder_name

    @property
    def place_label(self) -> Optional[str]:
        if self.territory is not None:
            return self.territory.name
        if self.marker is not None:
            return self.marker.label
        return self.place_name

    @property
    def place_lost(self) -> bool:
        """It pointed at a territory or project that no longer exists."""
        return self.place is None and self.place_name is not None


class AddressCodeRequest(Base):
    """A player (for their own territory or project) or a member holding
    manage_territory (for their faction's) asking for a code. An admin
    accepting it gives the smallest code never used."""

    __tablename__ = "address_code_requests"
    __table_args__ = (
        CheckConstraint(
            "(territory_id IS NOT NULL AND marker_id IS NULL) OR "
            "(territory_id IS NULL AND marker_id IS NOT NULL)",
            name="ck_address_code_request_one_place",
        ),
        Index(
            "uq_address_code_request_territory",
            "territory_id",
            unique=True,
            postgresql_where=text("status = 'PENDING' AND territory_id IS NOT NULL"),
        ),
        Index(
            "uq_address_code_request_marker",
            "marker_id",
            unique=True,
            postgresql_where=text("status = 'PENDING' AND marker_id IS NOT NULL"),
        ),
    )

    request_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    territory_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("map_territories.territory_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    territory = relationship("MapTerritory")
    marker_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("map_markers.marker_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    marker = relationship("MapMarker")

    requested_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    requested_by = relationship("User", foreign_keys=[requested_by_user_id])
    message: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    # A JoinRequestStatus value: PENDING, ACCEPTED, REFUSED, CANCELLED
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="PENDING")
    reason: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    decided_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    code_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("address_codes.code_id", ondelete="SET NULL"), nullable=True
    )
    code = relationship("AddressCode")

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )

    @property
    def place(self):
        return self.territory or self.marker

    @property
    def place_kind(self) -> str:
        return "territory" if self.territory_id is not None else "project"

    @property
    def place_label(self) -> Optional[str]:
        if self.territory is not None:
            return self.territory.name
        return self.marker.label if self.marker is not None else None

    @property
    def map_name(self) -> Optional[str]:
        place = self.place
        return place.map_name if place else None

    @property
    def holder(self) -> Optional[str]:
        place = self.place
        return place.owner_name if place else None

    @property
    def requested_by_name(self) -> Optional[str]:
        return self.requested_by.username if self.requested_by else None

    @property
    def code_value(self) -> Optional[str]:
        return self.code.code if self.code else None
