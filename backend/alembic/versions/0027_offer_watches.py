"""offer alerts, and the notify_watches preference

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-07 02:00:00.000000

- offer_watches: a keyword (plus an optional type and currency) a user wants
  to be told about when a matching offer is published;
- user_preferences.notify_watches: switch those notifications off.

Downgrade drops the table and the column.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0027"
down_revision: Union[str, Sequence[str], None] = "0026"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column(
            "notify_watches", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
    )
    op.create_table(
        "offer_watches",
        sa.Column("watch_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("keyword", sa.String(length=100), nullable=False),
        sa.Column("keyword_normalized", sa.String(length=100), nullable=False),
        sa.Column("offer_type", sa.String(length=4), nullable=True),
        sa.Column("currency_id", sa.Integer(), nullable=True),
        sa.Column("last_notified_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["currency_id"], ["currencies.currency_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("watch_id"),
    )
    op.create_index("ix_offer_watches_user_id", "offer_watches", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_offer_watches_user_id", table_name="offer_watches")
    op.drop_table("offer_watches")
    op.drop_column("user_preferences", "notify_watches")
