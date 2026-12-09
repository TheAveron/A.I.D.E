"""faction document history

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-09 00:00:00.000000

- faction_documents: one row per faction document (identity kept across
  renames, deletion date for a restore);
- faction_document_versions: every saved title and body.

Both start empty: an existing document gets its first version, "imported",
the first time it is saved or its history is read.

Downgrade drops both tables (the files themselves are untouched).
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0032"
down_revision: Union[str, Sequence[str], None] = "0031"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "faction_documents",
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("faction_id", sa.Integer(), nullable=False),
        sa.Column("doc_name", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by_name", sa.String(length=50), nullable=True),
        sa.ForeignKeyConstraint(
            ["faction_id"], ["factions.faction_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("document_id"),
    )
    op.create_index(
        "ix_faction_documents_faction",
        "faction_documents",
        ["faction_id", "doc_name"],
    )
    op.create_table(
        "faction_document_versions",
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("restored_from", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("author_user_id", sa.Integer(), nullable=True),
        sa.Column("author_name", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"], ["faction_documents.document_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"], ["users.user_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("version_id"),
        sa.UniqueConstraint("document_id", "number", name="uq_document_version_number"),
    )


def downgrade() -> None:
    op.drop_table("faction_document_versions")
    op.drop_index("ix_faction_documents_faction", table_name="faction_documents")
    op.drop_table("faction_documents")
