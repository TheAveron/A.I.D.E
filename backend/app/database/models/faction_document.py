from datetime import datetime
from typing import Optional

from sqlalchemy import (DateTime, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..clock import utcnow
from ..database import Base


class FactionDocument(Base):
    """The history of one faction document.

    The current text stays in its markdown file (AgeOfSteam/factions/...):
    this row gives the document an identity that survives a rename, and
    remembers it once it is deleted so that it can be brought back. A new
    document with the name of a deleted one is another document.
    """

    __tablename__ = "faction_documents"
    __table_args__ = (Index("ix_faction_documents_faction", "faction_id", "doc_name"),)

    document_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    faction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("factions.faction_id", ondelete="CASCADE"), nullable=False
    )

    # File name without ".md" (normalize(title)), follows renames
    doc_name: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )

    # Set when the file is deleted: the versions are kept for a restore
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    deleted_by_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    versions: Mapped[list["FactionDocumentVersion"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="FactionDocumentVersion.number",
    )

    def __repr__(self) -> str:
        return f"<FactionDocument {self.document_id} {self.doc_name!r}>"


class FactionDocumentVersion(Base):
    """One saved state of a faction document: its title and body."""

    __tablename__ = "faction_document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "number", name="uq_document_version_number"),
    )

    version_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("faction_documents.document_id", ondelete="CASCADE"),
        nullable=False,
    )

    # 1, 2, 3... within the document
    number: Mapped[int] = mapped_column(Integer, nullable=False)

    # A DocumentAction value: created, edited, restored, imported
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    # For "restored": the version that was brought back
    restored_from: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    # None: written before the history existed, or outside the site
    author_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    author_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )

    document: Mapped[FactionDocument] = relationship(back_populates="versions")

    def __repr__(self) -> str:
        return f"<FactionDocumentVersion {self.document_id}#{self.number}>"
