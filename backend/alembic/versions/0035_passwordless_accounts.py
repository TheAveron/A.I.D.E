"""passwordless accounts: users created with Discord have no password

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-09 14:00:00.000000

users.hashed_password becomes nullable: an account created with Discord has
no password until its owner sets one (confirmed through Discord).

Downgrade puts NOT NULL back, and stops if some account has no password:
give those accounts a password first (admin, "Réinitialiser").
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0035"
down_revision: Union[str, Sequence[str], None] = "0034"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "users", "hashed_password", existing_type=sa.String(length=128), nullable=True
    )


def downgrade() -> None:
    missing = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM users WHERE hashed_password IS NULL"))
        .scalar()
    )
    if missing:
        raise RuntimeError(
            f"{missing} account(s) have no password: set one before downgrading"
        )
    op.alter_column(
        "users", "hashed_password", existing_type=sa.String(length=128), nullable=False
    )
