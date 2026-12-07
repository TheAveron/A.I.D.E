"""line_notices: disruptions, works and closures announced on a line

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-07 00:30:00.000000

One table: a notice gives a line a status (NORMAL, DISRUPTED, WORKS, CLOSED)
and a message, from `starts_at` until `ends_at` (open-ended when null) or
until somebody closes it (`closed_at`). Deleting a line deletes its notices.
Downgrade drops the table.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0026"
down_revision: Union[str, Sequence[str], None] = "0025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "line_notices",
        sa.Column("notice_id", sa.Integer(), nullable=False),
        sa.Column("line_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("closed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("author_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["line_id"], ["lines.line_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["closed_by_user_id"], ["users.user_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"], ["users.user_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("notice_id"),
    )
    op.create_index("ix_line_notices_line_id", "line_notices", ["line_id"])
    op.create_index(
        "ix_line_notices_line_closed", "line_notices", ["line_id", "closed_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_line_notices_line_closed", table_name="line_notices")
    op.drop_index("ix_line_notices_line_id", table_name="line_notices")
    op.drop_table("line_notices")
