"""address codes: the registry of package address prefixes

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-09 16:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0042"
down_revision: Union[str, Sequence[str], None] = "0041"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "address_codes",
        sa.Column("code_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=2), nullable=False),
        sa.Column("territory_id", sa.Integer(), nullable=True),
        sa.Column("marker_id", sa.Integer(), nullable=True),
        sa.Column("faction_id", sa.Integer(), nullable=True),
        sa.Column("holder_name", sa.String(length=100), nullable=True),
        sa.Column("place_name", sa.String(length=80), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("retired_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("code ~ '^[0-9]{2}$'", name="ck_address_code_format"),
        sa.CheckConstraint(
            "(territory_id IS NULL) OR (marker_id IS NULL)",
            name="ck_address_code_one_place",
        ),
        sa.ForeignKeyConstraint(
            ["territory_id"], ["map_territories.territory_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["marker_id"], ["map_markers.marker_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["faction_id"], ["factions.faction_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("code_id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_address_codes_faction_id", "address_codes", ["faction_id"])
    op.create_index(
        "uq_address_code_territory",
        "address_codes",
        ["territory_id"],
        unique=True,
        postgresql_where=sa.text("territory_id IS NOT NULL AND retired_at IS NULL"),
    )
    op.create_index(
        "uq_address_code_marker",
        "address_codes",
        ["marker_id"],
        unique=True,
        postgresql_where=sa.text("marker_id IS NOT NULL AND retired_at IS NULL"),
    )

    op.create_table(
        "address_code_requests",
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("territory_id", sa.Integer(), nullable=True),
        sa.Column("marker_id", sa.Integer(), nullable=True),
        sa.Column("requested_by_user_id", sa.Integer(), nullable=True),
        sa.Column("message", sa.String(length=300), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("decided_by_user_id", sa.Integer(), nullable=True),
        sa.Column("code_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "(territory_id IS NOT NULL AND marker_id IS NULL) OR "
            "(territory_id IS NULL AND marker_id IS NOT NULL)",
            name="ck_address_code_request_one_place",
        ),
        sa.ForeignKeyConstraint(
            ["territory_id"], ["map_territories.territory_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["marker_id"], ["map_markers.marker_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"], ["users.user_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_user_id"], ["users.user_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["code_id"], ["address_codes.code_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("request_id"),
    )
    op.create_index(
        "ix_address_code_requests_territory_id",
        "address_code_requests",
        ["territory_id"],
    )
    op.create_index(
        "ix_address_code_requests_marker_id", "address_code_requests", ["marker_id"]
    )
    op.create_index(
        "uq_address_code_request_territory",
        "address_code_requests",
        ["territory_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING' AND territory_id IS NOT NULL"),
    )
    op.create_index(
        "uq_address_code_request_marker",
        "address_code_requests",
        ["marker_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING' AND marker_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("address_code_requests")
    op.drop_table("address_codes")
