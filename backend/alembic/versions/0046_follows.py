"""follows: users follow a line, a station or a faction; public faction
announcements

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-13 11:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0046"
down_revision: Union[str, Sequence[str], None] = "0045"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "announcements",
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "follows",
        sa.Column("follow_id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "line_id",
            sa.Integer(),
            sa.ForeignKey("lines.line_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "station_id",
            sa.Integer(),
            sa.ForeignKey("stations.station_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "faction_id",
            sa.Integer(),
            sa.ForeignKey("factions.faction_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "(line_id IS NOT NULL)::int + (station_id IS NOT NULL)::int"
            " + (faction_id IS NOT NULL)::int = 1",
            name="ck_follows_one_target",
        ),
    )
    for column in ("user_id", "line_id", "station_id", "faction_id"):
        op.create_index(f"ix_follows_{column}", "follows", [column])
    for column in ("line_id", "station_id", "faction_id"):
        target = column.removesuffix("_id")
        op.create_index(
            f"uq_follows_user_{target}", "follows", ["user_id", column], unique=True
        )


def downgrade() -> None:
    op.drop_table("follows")
    op.drop_column("announcements", "is_public")
