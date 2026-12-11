"""discord forum import: schematics published on Discord, ghosts

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-10 23:00:00.000000

The schematics forum of the Discord server becomes the main place to
publish: a post with a .nbt file makes a schematic on the site, a new file
of its author a new version. Who has no account yet is kept as a "ghost"
(Discord id and name only), whose history goes to the account they create.
A schematic whose post is deleted on Discord is hidden, not deleted.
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
        "discord_ghosts",
        sa.Column("ghost_id", sa.Integer(), nullable=False),
        sa.Column("discord_id", sa.String(length=20), nullable=False),
        sa.Column("discord_username", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_action_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("ghost_id"),
        sa.UniqueConstraint("discord_id"),
    )
    op.add_column(
        "schematics", sa.Column("author_ghost_id", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        "fk_schematics_author_ghost",
        "schematics",
        "discord_ghosts",
        ["author_ghost_id"],
        ["ghost_id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "schematics",
        sa.Column(
            "origin", sa.String(length=10), server_default="site", nullable=False
        ),
    )
    op.add_column("schematics", sa.Column("hidden_at", sa.DateTime(), nullable=True))
    op.add_column(
        "schematic_versions",
        sa.Column("uploaded_by_ghost_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_schematic_versions_uploaded_by_ghost",
        "schematic_versions",
        "discord_ghosts",
        ["uploaded_by_ghost_id"],
        ["ghost_id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "schematic_versions",
        sa.Column("discord_message_id", sa.String(length=20), nullable=True),
    )
    op.create_unique_constraint(
        "uq_schematic_versions_discord_message",
        "schematic_versions",
        ["discord_message_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_schematic_versions_discord_message", "schematic_versions", type_="unique"
    )
    op.drop_column("schematic_versions", "discord_message_id")
    op.drop_constraint(
        "fk_schematic_versions_uploaded_by_ghost",
        "schematic_versions",
        type_="foreignkey",
    )
    op.drop_column("schematic_versions", "uploaded_by_ghost_id")
    op.drop_column("schematics", "hidden_at")
    op.drop_column("schematics", "origin")
    op.drop_constraint("fk_schematics_author_ghost", "schematics", type_="foreignkey")
    op.drop_column("schematics", "author_ghost_id")
    op.drop_table("discord_ghosts")
