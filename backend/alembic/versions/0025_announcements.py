"""announcements, and the manage_announcements role permission

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-07 00:30:00.000000

- announcements: a message for the whole server (faction_id null) or for one
  faction: Markdown text, pinned or not, with an optional end date;
- roles.manage_announcements: who may write a faction's announcements besides
  its leader. The leader and deputy roles ("Chef", "Chef Adjoint") get it.

Downgrade drops the table and the column.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0025"
down_revision: Union[str, Sequence[str], None] = "0024"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "roles",
        sa.Column(
            "manage_announcements",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.execute(
        "UPDATE roles SET manage_announcements = TRUE "
        "WHERE name IN ('Chef', 'Chef Adjoint')"
    )

    op.create_table(
        "announcements",
        sa.Column("announcement_id", sa.Integer(), nullable=False),
        sa.Column("faction_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("pinned", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("author_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["faction_id"], ["factions.faction_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"], ["users.user_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("announcement_id"),
    )
    op.create_index("ix_announcements_faction", "announcements", ["faction_id"])


def downgrade() -> None:
    op.drop_index("ix_announcements_faction", table_name="announcements")
    op.drop_table("announcements")
    op.drop_column("roles", "manage_announcements")
